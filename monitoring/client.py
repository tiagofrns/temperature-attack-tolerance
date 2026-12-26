"""Probe the customer endpoint and verify the average independently."""
import math
import os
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
        return "timeout", None
    except requests.RequestException:
        return "connection_error", None
    finally:
        DURATION.observe(time.monotonic() - started)
    if response.status_code != 200:
        return "http_error", None
    try:
        value = response.json()["average_temperature"]
        if value is None or (type(value) in (float, int) and math.isfinite(value)):
            return None, value
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return "invalid_response", None


def probe(url, stats_url, fixed=False):
    # A concurrent write makes a live comparison inconclusive. The fixed
    # experiment has a known mean and needs no extra Storage requests.
    before = None if fixed else snapshot(stats_url)
    error, value = read_average(url)
    OBSERVED.set(math.nan if value is None else value)
    EXPECTED.set(math.nan)
    if error:
        return error
    if fixed:
        expected = 24.0
    else:
        after = snapshot(stats_url)
        if before is None or after is None:
            return "reference_unavailable"
        if before != after:
            return "data_changed"
        count, total = before
        if not count:
            return "no_data" if value is None else "wrong_average"
        expected = round(total / count, 2)
    EXPECTED.set(expected)
    if value is None:
        return "invalid_response"
    return "success" if value == expected else "wrong_average"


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
    start_http_server(8002)
    previous = None
    while True:
        outcome = probe(url, stats, fixed)
        if outcome == "wrong_average":
            LAST_WRONG.set_to_current_time()
        REQUESTS.labels(outcome).inc()
        SUCCESS.set(math.nan if outcome in UNKNOWN else int(outcome == "success"))
        LAST.set_to_current_time()
        if outcome != previous:
            print(f"Client: {outcome}", flush=True)
            previous = outcome
        time.sleep(interval)


if __name__ == "__main__":
    main()
