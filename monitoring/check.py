"""Read-only smoke check for Compose or the Incus/K3s laboratory."""
import argparse
import json
import sys
import time
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

LOCAL = build_opener(ProxyHandler({}))
INCUS = "10.171.72.21"


def get(path, host="127.0.0.1"):
    with LOCAL.open(f"http://{host}:{path}", timeout=4) as response:
        return json.load(response)


def query(expression, host="127.0.0.1"):
    result = get("9090/api/v1/query?" + urlencode({"query": expression}), host)
    return result["data"]["result"]


def check_rate_limit(groups, host="127.0.0.1"):
    counter = "mtd_rate_limit_rejections_total"
    required = {"AnalyticsRateLimitRejections", "AnalyticsClientImpact"}
    ready = {r["name"] for g in groups for r in g["rules"]
             if r["health"] == "ok" and counter in r["query"]}
    if required - ready:
        return f"Missing, outdated or unhealthy HTTP 429 rules: {sorted(required - ready)}"

    def routes(metric):
        return {(s["metric"]["instance"], s["metric"]["backend"])
                for s in query(metric + '{job="analytics"}', host)}

    expected = routes("mtd_backend_active")
    if not expected or routes(counter) != expected:
        return "Waiting for an HTTP 429 counter for each configured proxy backend"


def check_incus():
    expected = {"analytics", "client", "dns_client", "health", "mail-security",
                "prometheus", "pushgateway", "resources"}
    targets = get("9090/api/v1/targets", INCUS)["data"]["activeTargets"]
    up = {t["labels"]["job"] for t in targets if t["health"] == "up"}
    if expected - up:
        return f"Incus targets missing or down: {sorted(expected - up)}"
    groups = get("9090/api/v1/rules", INCUS)["data"]["groups"]
    error = check_rate_limit(groups, INCUS)
    if error:
        return error
    rules = {r["name"] for g in groups if g["name"] == "temperature-client"
             for r in g["rules"] if r["health"] == "ok"}
    required = {"AnalyticsWrongAverage", "ClientStalled", "ClientRequestFailed",
                "ClientValidationUnavailable"}
    if required - rules:
        return f"Client rules missing or unhealthy: {sorted(required - rules)}"
    for expr, count in {
        'service_up{job="health"} == 1': 4,
        'resource_collection_up{job="resources"} == 1': 1,
        'analytics_rate_limit_per_second{job="analytics"}': 1,
        'time() - client_last_probe_timestamp_seconds{job="client"} < 35': 1,
        'client_last_request_success{job="client"} == 1': 1,
    }.items():
        if len(query(expr, INCUS)) != count:
            return f"Waiting for {count} series matching {expr}"
    matches = query('client_observed_temperature_celsius{job="client"} == '
                    'client_expected_temperature_celsius{job="client"}', INCUS)
    if len(matches) != 1:
        return "Waiting for a verified average from the temperature client"
    average = matches[0]["value"][1]
    if query('ALERTS{alertstate="firing"}', INCUS):
        return "Active alerts. Check http://10.171.72.21:9090/alerts"
    print(f"Incus: {len(up)} targets up, verified average {average} °C, no firing alerts.")


def check(fixed):
    services = {"analytics-flask", "ingestion", "storage"}
    if not fixed:
        services.add("sensor")
    expected = {"analytics:5003", "client:8002", "health-exporter:8000",
                "localhost:9090", "alertmanager:9093"} | {s + ":8001" for s in services}
    targets = get("9090/api/v1/targets")["data"]["activeTargets"]
    healthy = {t["labels"]["instance"] for t in targets if t["health"] == "up"}
    if healthy != expected or len(targets) != len(expected):
        return f"Expected {len(expected)} targets, {len(healthy)} up. Missing {sorted(expected - healthy)}"
    error = check_rate_limit(get("9090/api/v1/rules")["data"]["groups"])
    if error:
        return error
    tests = {
        "service_up == 1": 3,
        "resource_collection_up == 1": len(services),
        "container_memory_current_bytes > 0": len(services),
        "container_cpu_usage_seconds_total >= 0": len(services),
        'client_requests_total{outcome="success"} > 0': 1,
        "time() - client_last_probe_timestamp_seconds < 30": 1,
        "client_observed_temperature_celsius == client_expected_temperature_celsius": 1,
        "analytics_rate_limit_per_second": 1,
    }
    if fixed:
        tests.update({"storage_measurements == 3": 1, "client_expected_temperature_celsius == 24": 1})
    else:
        tests["time() - sensor_last_success_timestamp_seconds < 20"] = 1
    for expr, count in tests.items():
        if len(query(expr)) != count:
            return f"Waiting for {count} series matching {expr}"
    alerts = get("9093/api/v2/alerts")
    if alerts or query('ALERTS{alertstate="firing"}'):
        return "Active alerts. Check http://127.0.0.1:9090/alerts and http://127.0.0.1:9093"
    print(f"{len(healthy)} targets up, {len(services)} resource exporters, verified average, no firing alerts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reference", action="store_true", help="Expect the fixed 24 °C dataset")
    mode.add_argument("--incus", action="store_true", help="Verify monitoring on Incus and K3s")
    parser.add_argument("--wait", type=int, default=45, help="Maximum wait in seconds")
    args = parser.parse_args()
    deadline = time.monotonic() + args.wait
    while True:
        try:
            error = check_incus() if args.incus else check(args.reference)
        except (OSError, ValueError, KeyError) as exc:
            error = str(exc)
        if error is None:
            break
        if time.monotonic() >= deadline:
            sys.exit(error)
        time.sleep(2)
