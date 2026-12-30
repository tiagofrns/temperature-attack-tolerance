"""Probe the customer endpoint and verify the average independently."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import re
import threading
import time

import requests
from prometheus_client import Counter, Gauge, Histogram, start_http_server

OUTCOMES = ("success", "wrong_average", "invalid_response", "http_error", "timeout",
            "connection_error", "no_data", "data_changed", "reference_unavailable")
REQUESTS = Counter("client_requests_total", "Completed Analytics probes", ["outcome"])
DURATION = Histogram("client_request_duration_seconds", "Analytics latency excluding reference reads",
                     buckets=(.005, .01, .025, .05, .075, .1, .15, .25, .5, 1, 2, 5))
SUCCESS = Gauge("client_last_request_success", "Last result verified (1), failed (0) or unknown (NaN)")
LAST_WRONG = Gauge("client_last_wrong_average_timestamp_seconds", "Last verified numeric mismatch")
LAST = Gauge("client_last_probe_timestamp_seconds", "End of the most recent probe")
OBSERVED = Gauge("client_observed_temperature_celsius", "Last numeric answer or NaN")
EXPECTED = Gauge("client_expected_temperature_celsius", "Last trustworthy reference or NaN")
UNKNOWN = ("data_changed", "reference_unavailable", "no_data")
TIMEOUT = (1, 5)


def snapshot(url):
    try:
        response = requests.get(url, timeout=(1, 2), allow_redirects=False)
        if response.status_code != 200:
            return None
        stats = response.json()
        count, total = stats["measurements"], stats["sum_temperature"]
        if (type(count) is int and count >= 0 and type(total) in (float, int)
                and math.isfinite(total)):
            return count, total
    except (requests.RequestException, KeyError, TypeError, ValueError, OverflowError):
        pass
    return None


def read_average(url):
    started = time.monotonic()
    try:
        response = requests.get(url, timeout=TIMEOUT, allow_redirects=False)
    except requests.Timeout:
        return "timeout", None, None
    except requests.RequestException:
        return "connection_error", None, None
    finally:
        DURATION.observe(time.monotonic() - started)
    request_id = response.headers.get("X-Request-ID", "")
    if not re.fullmatch("[0-9a-f]{32}", request_id):
        request_id = None
    if response.status_code != 200:
        return "http_error", None, request_id
    try:
        value = response.json()["average_temperature"]
        if value is None or (type(value) in (float, int) and math.isfinite(value)):
            return None, value, request_id
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return "invalid_response", None, request_id


def probe(url, stats_url, fixed=False):
    # A concurrent write makes a live comparison inconclusive. The fixed
    # experiment has a known mean and needs no extra Storage requests.
    before = None if fixed else snapshot(stats_url)
    error, value, request_id = read_average(url)
    expected = None
    outcome = error
    if not error:
        if fixed:
            expected = 24.0
        else:
            after = snapshot(stats_url)
            if before is None or after is None:
                outcome = "reference_unavailable"
            elif before != after:
                outcome = "data_changed"
            elif not before[0]:
                outcome = "no_data" if value is None else "wrong_average"
            else:
                expected = round(before[1] / before[0], 2)
        if expected is not None:
            outcome = ("invalid_response" if value is None else
                       "success" if value == expected else "wrong_average")
    return dict(request_id=request_id, outcome=outcome, observed=value, expected=expected)


# Keep IDs out of Prometheus labels. Only the internal dashboard reader needs them.
checks = deque(maxlen=180)
checks_lock = threading.Lock()


class ValidationHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/validations":
            self.send_error(404)
            return
        with checks_lock:
            results = {c["request_id"]: {k: c[k] for k in ("outcome", "expected", "observed")}
                       for c in checks}
        body = json.dumps(results, allow_nan=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    url = os.getenv("ANALYTICS_URL", "http://analytics:5003/average")
    stats = os.getenv("STATS_URL", "http://storage:5002/stats")
    fixed = os.getenv("CLIENT_REFERENCE") == "true"
    interval = float(os.getenv("CLIENT_INTERVAL_SECONDS", "2"))
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError("CLIENT_INTERVAL_SECONDS must be positive and finite")
    for outcome in OUTCOMES:
        REQUESTS.labels(outcome)
    SUCCESS.set(math.nan)
    OBSERVED.set(math.nan)
    EXPECTED.set(math.nan)
    start_http_server(8002)
    if os.getenv("CLIENT_VALIDATIONS") == "true":
        server = ThreadingHTTPServer(("0.0.0.0", 8003), ValidationHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    while True:
        check = probe(url, stats, fixed)
        outcome = check["outcome"]
        OBSERVED.set(math.nan if check["observed"] is None else check["observed"])
        EXPECTED.set(math.nan if check["expected"] is None else check["expected"])
        if check["request_id"]:
            with checks_lock:
                checks.append(check)
        if outcome == "wrong_average":
            LAST_WRONG.set_to_current_time()
        REQUESTS.labels(outcome).inc()
        SUCCESS.set(math.nan if outcome in UNKNOWN else int(outcome == "success"))
        LAST.set_to_current_time()
        print(json.dumps({"msg": "client_validation", "at": int(time.time() * 1000), **check},
                         allow_nan=False), flush=True)
        time.sleep(interval)


if __name__ == "__main__":
    main()
