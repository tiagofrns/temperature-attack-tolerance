# Horizontal scaling with round-robin

[Policy comparison](scaling-random.md) · [Results](scaling.csv) · [Five-second blocks](scaling-blocks.csv) · [Rotations](scaling-rotations.csv)

At 50 concurrent clients, a second replica of each implementation reduced
p95 from 234.88 to 128.46 ms. A third reduced it to 121.44 ms and added
42.56 MiB of average memory use. Median latency rose from 55.15 to 62.32 ms
between one and three replicas. The improvement was concentrated in slower
reads.

![K3s p95 with one, two and three replicas per implementation](scaling.svg)

## Method

On 29 December 2026 we scaled Flask, Go and Rust together, in descending
order from three replicas to one. Each configuration ran once for 90 s.
The Go proxy (`814de34a4454`) and shared Storage each had one pod. Test
pods had limits of 500 mCPU and 128 MiB on the same worker with two logical
CPUs and 896 MiB of RAM. Only the active implementation received client
traffic, so nine Analytics pods meant three active replicas at a time.

The generator on the K3s control-plane node sent two warm-up bursts of
five reads. We excluded them. It then sent one synchronized burst per
second. Each load appeared in six five-second blocks, for 30 bursts at
each of 5, 20 and 50 clients. We disabled the rate limit on temporary
Analytics pods only. Every one of the 6,750 reads returned 25.42 °C without
cache or fallback. Latency includes the connection and response body.

## Results

All latencies are in ms. CPU and memory totals include the proxy, every
test replica and shared Storage, sampled from cgroups every 200 ms.

| Clients | Replicas | Correct | Reads/s | Mean | p50 | p95 | p99 | CPU (mCPU) | RAM (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 150/150 | 5 | 13.24 | 12.49 | 22.21 | 23.19 | 34.7 | 95.9 |
| 5 | 2 | 150/150 | 5 | 12.90 | 12.63 | 20.71 | 21.85 | 33.5 | 148.8 |
| 5 | 3 | 150/150 | 5 | 13.67 | 12.99 | 21.14 | 24.14 | 40.4 | 191.9 |
| 20 | 1 | 600/600 | 20 | 29.44 | 25.69 | 62.54 | 77.26 | 74.2 | 96.0 |
| 20 | 2 | 600/600 | 20 | 30.23 | 28.08 | 53.90 | 84.51 | 76.9 | 149.1 |
| 20 | 3 | 600/600 | 20 | 29.47 | 28.46 | 51.01 | 55.75 | 83.0 | 192.6 |
| 50 | 1 | 1500/1500 | 50 | 80.78 | 55.15 | 234.88 | 269.91 | 171.2 | 95.6 |
| 50 | 2 | 1500/1500 | 50 | 69.34 | 59.38 | 128.46 | 170.66 | 175.2 | 147.7 |
| 50 | 3 | 1500/1500 | 50 | 68.93 | 62.32 | 121.44 | 132.02 | 172.3 | 190.3 |

## Distribution by replica

The p95 values below use the 50-client workload. The pod counts cover all
loads and include functional probes. The proxy reuses connections, so
Kubernetes can distribute requests unevenly across replicas.

| Variant | Replicas | p95 at 50 clients (ms) | Replies per pod, including probes |
| --- | ---: | ---: | --- |
| Flask | 1 | 251.08 | 758 |
| Flask | 2 | 159.66 | 372 / 386 |
| Flask | 3 | 125.94 | 247 / 260 / 251 |
| Go | 1 | 118.90 | 758 |
| Go | 2 | 113.55 | 427 / 331 |
| Go | 3 | 114.21 | 224 / 232 / 302 |
| Rust | 1 | 122.80 | 758 |
| Rust | 2 | 107.85 | 374 / 384 |
| Rust | 3 | 115.47 | 287 / 290 / 181 |

With one replica and 50 clients, Flask recorded 21 CPU-throttled periods.
Across Analytics the count fell to two and one with two and three
replicas, while Storage recorded 21 in each of those configurations.
The counter measures periods, not their duration. These samples alone
cannot establish that Storage was saturated.

Each run completed a full Flask to Go to Rust to Flask cycle. The 450
reads in the bursts adjacent to all nine switches succeeded. The switches
fell between measured bursts. The [comparison](scaling-random.md#scheduled-rotations)
separates them from reactive failovers.

## Scope

All configurations used the same worker. We excluded preliminary runs
with temporary Storage after resource constraints interrupted the
three-replica setup and repeated the full sequence with the regular
Storage service. These measurements do not establish maximum capacity
or validate publication with multiple replicas.
