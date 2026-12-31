"""Recompute the reported baseline percentiles and check archived totals offline."""

import csv
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(filename):
    with (HERE / filename).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def totals(records, *fields):
    return tuple(sum(int(row[key]) for row in records) for key in fields)


def baseline():
    """Pool individual latencies across runs, without averaging percentiles."""
    groups = defaultdict(list)
    by_run = Counter()
    for row in rows("baseline-latencies.csv"):
        key = (row["environment"], row["route"], int(row["clients"]), float(row["period_s"]))
        groups[key].append(float(row["elapsed_ms"]))
        by_run[key + (row["repeat"],)] += 1

    runs = rows("runs.csv")
    require(len(runs) == len(by_run) == 90, "Unexpected number of baseline runs")
    require(totals(runs, "sent", "ok") == (8712, 8712), "Baseline read count differs")
    for run in runs:
        route = run["mode"]
        if route == "static":
            route += "-" + run["fixed_backend"]
        key = (run["environment"], route, int(run["clients"]), float(run["period_s"]), run["repeat"])
        require(by_run.pop(key, None) == int(run["ok"]), f"Missing or inconsistent run: {key}")

    print("Baseline: 90 runs, 8712 reads. Pooled latencies in ms.")
    print("Environment  Route          Clients  Period (s)   Reads      p50      p95      p99")
    for (environment, route, clients, period), sample in sorted(groups.items()):
        sample.sort()
        values = [sample[ceil(p * len(sample)) - 1] for p in (0.50, 0.95, 0.99)]
        print(f"{environment:12} {route:14} {clients:7} {period:11.1f} {len(sample):7}",
              *(f"{value:8.2f}" for value in values))


def failover():
    for filename, lost, retries in (("failover.csv", 281, 6), ("failover-timeouts.csv", 0, 154)):
        runs = rows(filename)
        require(len(runs) == 18, f"Expected 18 trials in {filename}")
        require(totals(runs, "scheduled_rotations") == (0,), f"Unexpected timer switch in {filename}")
        automatic = [r for r in runs if r["mode"] in ("random", "round-robin")]
        counts = totals(automatic, "requests", "lost", "successful_retries")
        require(counts == (4800, lost, retries), f"Automatic failover totals differ in {filename}")
        stalls = [r for r in automatic if r["fault"] == "stall"]
        require(totals(stalls, "requests", "lost") == (2400, lost), f"Stall totals differ in {filename}")
        print(f"{filename}: automatic modes lost {lost}/2400 reads during stalls and 0/2400 "
              f"during crashes. Successful retries across both faults: {retries}")


def scaling():
    for name, timers, failovers, adjacent in (("scaling", 9, 0, 450), ("scaling-random", 8, 2, 485)):
        samples = rows(name + ".csv")
        require(totals(samples, "sent", "correct") == (6750, 6750), f"Scaling total differs in {name}")
        events = rows(name + "-rotations.csv")
        reasons = Counter(event["reason"] for event in events)
        require(reasons["timer"] == timers and reasons["failover"] == failovers,
                f"Route changes differ in {name}")
        scheduled = [r for r in events if r["reason"] == "timer"]
        # The round-robin CSV stores one burst size. Random records both bursts.
        sent = sum(int(r["sent"]) if "sent" in r else 2 * int(r["clients"]) for r in scheduled)
        correct = sum(int(r.get("correct", r.get("successes"))) for r in scheduled)
        require(sent == correct == adjacent, f"Adjacent burst counts differ in {name}")
        print(f"{name}: 6750 correct reads, {timers} timer switches, {failovers} failovers")


def releases():
    require(totals(rows("publication.csv"), "requests", "correct", "lost") == (28, 28, 0),
            "Publication and rollback counts differ")
    blocked = sum(r["result"] == "blocked" for r in rows("sigstore.csv"))
    require(blocked == 46, "Verifier outage count differs")
    combined = rows("combined.csv")
    require(totals(combined, "sent", "lost") == (106, 0), "Concurrent failure counts differ")
    require({r["grace_period"]: r["change_reason"] for r in combined}
            == {"default": "timer", "1s": "failover"}, "Unexpected route change reasons")
    print("Releases: 28 correct in-operation reads, 46 blocked admissions, 106 combined-failure reads")


if __name__ == "__main__":
    baseline()
    failover()
    scaling()
    releases()
