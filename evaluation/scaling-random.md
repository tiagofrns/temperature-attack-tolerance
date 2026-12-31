# Random and round-robin routing on K3s

[Round-robin method](scaling.md) · [Random results](scaling-random.csv) · [Blocks](scaling-random-blocks.csv) · [Switches](scaling-random-rotations.csv) · [Comparison](scaling-modes.csv)

The two policies returned the correct mean in **13,500 of 13,500 reads**.
Round-robin had the lower p95 in seven of the nine combinations. We used
the same images, Storage pod, resource limits and 90-burst sequence in both
modes. Each policy ran once per replica count, starting with three and
ending with one.

![Latency and initial route distribution at each load](scaling-modes.svg)

## Initial route and p95

| Clients | Replicas | Round-robin (ms) | Random (ms) | Change | Initial Flask / Go / Rust in random | Weighted p95 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 22.21 | 22.65 | +2.0% | 100 / 50 / 0 | n/a |
| 5 | 2 | 20.71 | 21.98 | +6.1% | 25 / 25 / 100 | 24.42 |
| 5 | 3 | 21.14 | 23.66 | +11.9% | 75 / 50 / 25 | 22.21 |
| 20 | 1 | 62.54 | 98.36 | +57.3% | 400 / 200 / 0 | n/a |
| 20 | 2 | 53.90 | 53.59 | -0.6% | 100 / 0 / 500 | n/a |
| 20 | 3 | 51.01 | 55.63 | +9.1% | 120 / 260 / 220 | 58.65 |
| 50 | 1 | 234.88 | 215.17 | -8.4% | 750 / 750 / 0 | n/a |
| 50 | 2 | 128.46 | 133.77 | +4.1% | 500 / 400 / 600 | 133.56 |
| 50 | 3 | 121.44 | 133.77 | +10.2% | 250 / 1000 / 250 | 156.72 |

The percentage uses round-robin as the reference. Counts refer to initial
attempts in random mode. For the weighted p95, each initial variant
receives one third of the total weight, split equally among its reads.
Durations include retries. The estimate is unavailable when any variant
received no initial attempts.

At 50 clients with three replicas, 1,000 of the 1,500 initial attempts
went to Go in random mode. Giving the three implementations equal weight
raised the estimated p95 from 133.77 to 156.72 ms using the same sample.
The observed routes and the short run length limit comparisons between
the two policies.

## Scheduled rotations

| Policy | Timed switches | Failovers | Correct reads adjacent to timed switches |
| --- | ---: | ---: | ---: |
| Round-robin | 9 | 0 | 450/450 |
| Random | 8 | 2 | 485/485 |

The adjacent reads are part of the 13,500 total. No measured requests
were in flight at a scheduled change. The comparison covers the bursts
before and after each switch. It cannot isolate the time spent switching
or establish how the timer affects in-flight reads.

Across all ten changes in random mode, the adjacent bursts contain 605
distinct requests. A 20-client burst belongs to both a scheduled switch
to Rust and the following failover to Go. Counting each window separately
would count those requests twice.

| Replicas per variant | Random route sequence | Failovers | Retried reads |
| ---: | --- | ---: | ---: |
| 1 | Flask → Go → Flask | 0 | 0 |
| 2 | Go → Rust → Flask → Rust | 0 | 0 |
| 3 | Go → Rust → Go → Flask → Rust → Go | 2 | 15 |

## Random-mode retries

With three replicas, 15 initial attempts on Rust reached the 1.2 s limit.
We matched each request ID to a successful Go response. Total latency
was 1.21 to 1.23 s. These reads accounted for five of 600 requests at 20
clients and ten of 1,500 at 50. Both fractions are below 1%, so p99 hides
these delays. We did not inject a fault or isolate the cause of the delay.

| Clients | Replicas | Correct | Retried | Mean (ms) | p50 (ms) | p99 (ms) | Max (ms) | CPU (mCPU) | RAM (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 150/150 | 0 | 15.77 | 15.69 | 25.65 | 26.80 | 42.1 | 93.0 |
| 5 | 2 | 150/150 | 0 | 12.45 | 11.97 | 25.89 | 26.55 | 40.2 | 147.1 |
| 5 | 3 | 150/150 | 0 | 14.81 | 13.97 | 29.25 | 30.57 | 44.8 | 200.8 |
| 20 | 1 | 600/600 | 0 | 44.80 | 37.87 | 105.67 | 114.24 | 93.7 | 93.2 |
| 20 | 2 | 600/600 | 0 | 28.42 | 27.12 | 61.92 | 65.86 | 79.9 | 148.6 |
| 20 | 3 | 600/600 | 5 | 38.80 | 25.36 | 65.31 | 1215.94 | 77.1 | 201.3 |
| 50 | 1 | 1500/1500 | 0 | 92.60 | 66.71 | 230.82 | 316.90 | 191.0 | 92.9 |
| 50 | 2 | 1500/1500 | 0 | 72.33 | 65.36 | 151.55 | 160.38 | 170.3 | 146.6 |
| 50 | 3 | 1500/1500 | 10 | 64.99 | 50.20 | 166.94 | 1229.77 | 157.1 | 200.6 |

### Replies per pod

| Replicas per variant | Flask | Go | Rust |
| ---: | --- | --- | --- |
| 1 | 1,258 | 1,008 | 8 |
| 2 | 303 / 330 | 216 / 217 | 656 / 552 |
| 3 | 146 / 149 / 158 | 437 / 476 / 420 | 151 / 221 / 133 |

These counters include probes and may include completions after the proxy
stopped waiting. The latency CSV counts only the final reply per client
request. The schedule, node activity, replica count and destination mix
varied together. The results describe these runs only.
