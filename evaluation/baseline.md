# Request latency

[All experiments](README.md) · [90 runs](runs.csv) · [8,712 reads](baseline-latencies.csv) · [Route changes](rotations.csv)

On 29 December 2026 we measured `GET /average` over six routes. Direct
Flask bypassed the proxy. The three fixed routes used one implementation
each. The automatic modes kept all three available. The 8,280 Compose and
432 K3s requests returned the expected means.

![Pooled Compose p95 and the range of the three run-level values](latency.svg)

## At 20 concurrent clients

At one burst per second, fixed Rust had the lowest pooled Compose p95
(32.80 ms). Fixed Go had a lower p99 than fixed Rust (74.03 vs. 89.39 ms).
Round-robin had the lowest p99 overall (55.52 ms). Each route contributed
600 reads at this load.

The following table groups responses by the implementation that served
them. Each entry gives p95 in milliseconds and the number of reads in parentheses.

| Responding backend | Fixed | Round-robin | Random |
| --- | ---: | ---: | ---: |
| Flask | 91.41 (600) | 51.70 (280) | 115.76 (180) |
| Go | 41.46 (600) | 22.76 (120) | 31.23 (220) |
| Rust | 32.80 (600) | 20.85 (200) | 32.51 (200) |

Flask served all 55 random-mode responses above 100 ms. Round-robin sent
more requests to Flask, yet none exceeded 100 ms. Destination counts alone
cannot account for this difference. Separate runs also differ in timing,
active containers and server implementations. Subtracting the direct
latency from the proxied measurement would not isolate proxy overhead.

## Workload and aggregation

- **Compose.** We seeded a temporary SQLite database with 20, 24 and 28 °C.
  The expected mean was 24 °C. Each run included two warm-up bursts and
  ten measured bursts. Each container had 0.5 CPU and 128 MiB.
- **K3s.** The sensor was stopped. Three readings summed to 76.25 °C and
  yielded 25.42 °C. One client on the control-plane node queried temporary
  workloads via ClusterIP. Each run included four warm-up reads and 24
  measured reads. The regular service retained its rate limit and NodePort.
- **Timing.** Clients opened a new connection per read with a 3 s deadline.
  Timing includes connection setup and the complete response. We checked
  the normal uncached mean and matched all 7,260 proxied request IDs to the
  recorded destinations. Automatic routes continued across repetitions.
- **Resources.** CPU uses the change in cgroup CPU time over wall time.
  Memory includes cache. Totals cover Storage, active test services and
  the proxy when present. Compose sampled once per round and K3s about
  every 250 ms.

Each row below pools the three runs for that workload. Latencies are in ms.
The range shows the smallest and largest **run-level** p95. The final
column counts replies by implementation.

### Compose, one client every second

| Route | Correct | Reads/s | p50 | p95 | p99 | Run p95 range | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Flask | 30/30 | 1.00 | 7.21 | 9.75 | 10.02 | 9.47 to 10.02 | 7.3 | 70.6 | 30 / 0 / 0 |
| Fixed Flask | 30/30 | 1.00 | 9.41 | 14.41 | 14.51 | 11.29 to 14.51 | 14.1 | 62.5 | 30 / 0 / 0 |
| Fixed Go | 30/30 | 1.00 | 5.77 | 78.95 | 82.37 | 6.89 to 82.37 | 7.6 | 42.2 | 0 / 30 / 0 |
| Fixed Rust | 30/30 | 1.00 | 5.18 | 7.09 | 8.70 | 6.13 to 8.70 | 6.9 | 46.2 | 0 / 0 / 30 |
| `round-robin` | 30/30 | 1.00 | 4.65 | 12.07 | 12.99 | 4.03 to 12.99 | 13.9 | 87.5 | 20 / 10 / 0 |
| `random` | 30/30 | 1.00 | 7.51 | 12.98 | 14.45 | 12.43 to 14.45 | 16.8 | 71.6 | 18 / 2 / 10 |

### Compose, five clients every second

| Route | Correct | Reads/s | p50 | p95 | p99 | Run p95 range | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Flask | 150/150 | 5.00 | 11.77 | 27.48 | 28.73 | 21.44 to 28.06 | 28.9 | 71.4 | 150 / 0 / 0 |
| Fixed Flask | 150/150 | 5.00 | 16.85 | 24.49 | 28.78 | 21.69 to 28.61 | 39.2 | 64.2 | 150 / 0 / 0 |
| Fixed Go | 150/150 | 5.00 | 7.69 | 13.49 | 19.42 | 11.47 to 17.32 | 18.4 | 42.5 | 0 / 150 / 0 |
| Fixed Rust | 150/150 | 5.00 | 8.70 | 13.75 | 17.52 | 10.46 to 14.90 | 21.9 | 49.1 | 0 / 0 / 150 |
| `round-robin` | 150/150 | 5.00 | 6.23 | 17.90 | 22.54 | 8.86 to 21.39 | 25.6 | 87.5 | 50 / 20 / 80 |
| `random` | 150/150 | 5.00 | 12.63 | 24.04 | 35.75 | 13.73 to 32.68 | 39.0 | 70.3 | 75 / 25 / 50 |

### Compose, 20 clients every second

| Route | Correct | Reads/s | p50 | p95 | p99 | Run p95 range | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Flask | 600/600 | 20.00 | 42.05 | 128.85 | 138.21 | 119.19 to 131.60 | 114.3 | 71.5 | 600 / 0 / 0 |
| Fixed Flask | 600/600 | 20.00 | 34.18 | 91.41 | 115.27 | 87.14 to 93.01 | 110.9 | 70.0 | 600 / 0 / 0 |
| Fixed Go | 600/600 | 20.00 | 17.48 | 41.46 | 74.03 | 30.08 to 70.08 | 63.9 | 44.1 | 0 / 600 / 0 |
| Fixed Rust | 600/600 | 20.00 | 16.46 | 32.80 | 89.39 | 29.17 to 36.50 | 72.9 | 53.9 | 0 / 0 / 600 |
| `round-robin` | 600/600 | 20.00 | 16.69 | 43.49 | 55.52 | 20.85 to 47.49 | 73.3 | 86.2 | 280 / 120 / 200 |
| `random` | 600/600 | 20.00 | 24.09 | 106.79 | 116.41 | 31.29 to 115.71 | 96.6 | 83.6 | 180 / 220 / 200 |

### Compose, 20 clients every 1.5 s

| Route | Correct | Reads/s | p50 | p95 | p99 | Run p95 range | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Flask | 600/600 | 13.33 | 35.89 | 115.23 | 122.38 | 58.22 to 117.98 | 66.3 | 69.7 | 600 / 0 / 0 |
| Fixed Flask | 600/600 | 13.33 | 34.71 | 98.15 | 105.12 | 84.26 to 101.86 | 79.0 | 63.4 | 600 / 0 / 0 |
| Fixed Go | 600/600 | 13.33 | 16.71 | 41.51 | 70.48 | 25.25 to 61.71 | 43.1 | 44.5 | 0 / 600 / 0 |
| Fixed Rust | 600/600 | 13.33 | 13.75 | 30.18 | 63.12 | 26.61 to 58.46 | 40.4 | 49.9 | 0 / 0 / 600 |
| `round-robin` | 600/600 | 13.33 | 14.65 | 37.81 | 57.09 | 22.79 to 52.84 | 47.5 | 85.7 | 60 / 400 / 140 |
| `random` | 600/600 | 13.33 | 22.90 | 111.43 | 127.29 | 28.89 to 118.79 | 61.0 | 80.3 | 200 / 400 / 0 |

### K3s, one client every 0.5 s

| Route | Correct | Reads/s | p50 | p95 | p99 | Run p95 range | CPU (mCPU) | RAM (MiB) | Flask / Go / Rust |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct Flask | 72/72 | 2.00 | 8.57 | 13.01 | 14.97 | 11.12 to 13.04 | 19.7 | 81.2 | 72 / 0 / 0 |
| Fixed Flask | 72/72 | 2.00 | 10.73 | 15.01 | 39.36 | 12.75 to 24.47 | 27.0 | 88.8 | 72 / 0 / 0 |
| Fixed Go | 72/72 | 2.00 | 4.99 | 9.60 | 14.36 | 7.02 to 10.35 | 18.1 | 43.2 | 0 / 72 / 0 |
| Fixed Rust | 72/72 | 2.00 | 8.95 | 24.46 | 61.05 | 7.96 to 30.26 | 23.0 | 38.3 | 0 / 0 / 72 |
| `round-robin` | 72/72 | 2.00 | 8.87 | 14.00 | 15.96 | 9.15 to 15.81 | 25.8 | 95.5 | 46 / 26 / 0 |
| `random` | 72/72 | 2.00 | 9.94 | 16.48 | 20.07 | 10.64 to 16.62 | 29.2 | 96.3 | 29 / 43 / 0 |

## Exclusions and variation

A five-client Rust warm-up hit the deadline and delayed the first measured
burst by 1.02 s. We repeated the complete block including warm-up. The
replacement gave a pooled p95 of 13.75 ms, compared with 11.49 ms had we
kept the delayed run. We retained the three single-client Go readings
above 50 ms because the measured bursts started on schedule.

<details>
<summary>Earlier measurements with the default rate limit</summary>

The 26 December runs covered direct and fixed Flask. The 29 December
runs used separate test instances with rate limiting disabled. Resource
collection and conditions differed between campaigns. The table records
the contrast without attributing the latency change to a single cause.

| Environment | Route | Clients | Period (s) | Reads | 429, Dec 26 | 429, Dec 29 | p95 Dec 26 (ms) | p95 Dec 29 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Compose | Direct Flask | 1 | 1.0 | 30 | 0 | 0 | 10.48 | 9.75 |
| Compose | Direct Flask | 5 | 1.0 | 150 | 0 | 0 | 24.32 | 27.48 |
| Compose | Direct Flask | 20 | 1.0 | 600 | 19 | 0 | 137.50 | 128.85 |
| Compose | Direct Flask | 20 | 1.5 | 600 | 0 | 0 | 120.13 | 115.23 |
| Compose | Fixed Flask | 1 | 1.0 | 30 | 0 | 0 | 11.36 | 14.41 |
| Compose | Fixed Flask | 5 | 1.0 | 150 | 0 | 0 | 25.85 | 24.49 |
| Compose | Fixed Flask | 20 | 1.0 | 600 | 30 | 0 | 121.67 | 91.41 |
| Compose | Fixed Flask | 20 | 1.5 | 600 | 0 | 0 | 128.72 | 98.15 |
| K3s | Direct Flask | 1 | 0.5 | 72 | 0 | 0 | 9.00 | 13.01 |
| K3s | Fixed Flask | 1 | 0.5 | 72 | 2 | 0 | 10.27 | 15.01 |

</details>
