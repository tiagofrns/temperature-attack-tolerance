# Experimental results

The measurements below come from the temperature service on 29 and 30
December 2026. Docker Compose and K3s ran on the same physical host with
separate SQLite volumes. The experiments measured latency, continuity and
admission decisions at specified loads. They did not determine peak capacity.

| Experiment | Observation | Records |
| --- | --- | --- |
| [Baseline latency](baseline.md) | 8,712 correct reads across six routes and 90 runs | [Runs](runs.csv) · [Individual latencies](baseline-latencies.csv) · [Routes](rotations.csv) |
| [Round-robin scaling](scaling.md) | At 50 clients, p95 fell from 234.88 to 128.46 ms with a second replica per variant | [Results](scaling.csv) · [Blocks](scaling-blocks.csv) · [Switches](scaling-rotations.csv) |
| [Random vs. round-robin](scaling-random.md) | 13,500 correct reads across both policies. Seventeen scheduled switches and two failovers | [Comparison](scaling-modes.csv) · [Random](scaling-random.csv) · [Blocks](scaling-random-blocks.csv) · [Switches](scaling-random-rotations.csv) |
| [Backend failure](failover.md) | Automatic modes lost 281 of 2,400 stalled reads initially and none in the repeated workload | [Initial](failover.csv) · [Revised](failover-timeouts.csv) |
| [Signed update and rollback](publication.md) | 13 correct reads during publication and 15 during rollback | [Timing](publication.csv) |
| [Verifier unavailable](publication.md#verifier-outage) | 46 creation attempts blocked. The running proxy served 34 reads during the outage window | [Admission probes](sigstore.csv) |
| [Concurrent failures](publication.md#concurrent-failures) | 53 correct reads per trial. Only the shorter grace period triggered failover | [Timeline](combined.csv) |
| [Monitoring and incident correlation](monitoring.md) | 48 reads matched six pods. A separate set of 44 client checks matched the proxy and Storage logs | [Wazuh and client records](monitoring.md) |

## Check the data offline

From the repository root, run the following command with Python 3.8 or
later. It uses only the standard library and does not contact the lab.

```bash
python3 evaluation/verify.py
```

The [script](verify.py) groups the individual baseline reads by environment,
route, client count and interval, checks each run against its recorded count,
and prints pooled p50, p95 and p99. It also checks aggregate totals for failover,
scaling and release experiments. It cannot verify live signatures or
reconstruct missing logs from summary rows.

## Interpreting the numbers

- A read counts once at the client even if the proxy retries. First-attempt
  destinations can differ from the final responding backend.
- A successful read required HTTP 200 and the expected mean from stable
  data. The load runs excluded cache responses and warm-up traffic.
- The load and forced-failure runs used temporary Analytics instances with
  rate limiting disabled. Release checks used the normal limit of five reads
  per second per peer IP per Analytics process.
- Reported percentiles use the observation at rank `ceil(p × N)` in sorted
  correct reads. Grafana estimates latency from histogram buckets.
- The bursts adjacent to a rotation and the per-pod counts describe subsets
  of the scaling runs. Counting them again would inflate the sample size.

See the [demonstration guide](../docs/demonstration.md) to observe the two
mechanisms. Repeating those steps does not recreate the historical timing
or the exact sequence of random destinations.
