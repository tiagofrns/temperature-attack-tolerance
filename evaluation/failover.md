# Backend failure and recovery

[All experiments](README.md) · [Initial trials](failover.csv) · [Revised trials](failover-timeouts.csv)

On 29 December 2026, we repeated the same 18 Compose trials after changing
the proxy timeouts. During stalls in automatic modes, client timeouts fell
from **281 of 2,400** to **zero of 2,400**. No scheduled rotation occurred
in either campaign. These trials measured reactive failover and retries.

![Losses and time to the first correct response with both proxy versions](failover-timeouts.svg)

## Before and after the timeout change

Each row covers 1,200 reads per version. Times are medians across three runs.
The first correct read must have started after the fault. Eligibility
measures the time from restart or resume until the proxy could select that
implementation again.

| Fault | Mode | Initial losses | Revised losses | First correct, initial | First correct, revised | Eligible again, revised |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Crash | Fixed Flask | 608 | 651 | 10.203 s | 10.851 s | 4.688 s |
| Crash | `round-robin` | 0 | 0 | 36.0 ms | 44.1 ms | 4.627 s |
| Crash | `random` | 0 | 0 | 32.4 ms | 46.3 ms | 2.698 s |
| Stall | Fixed Flask | 453 | 452 | 7.560 s | 7.497 s | 1.490 s |
| Stall | `round-robin` | 141 | 0 | 2.354 s | 1.206 s | 1.494 s |
| Stall | `random` | 140 | 0 | 2.360 s | 1.239 s | 1.503 s |

A crash usually closed the connection and let the proxy try another
implementation. A stall could keep the connection open. The initial proxy
allowed 3.5 s for response headers and 5 s overall. The client gave up at
3 s, even when the proxy had already moved newer requests to a healthy route.

The [revised handler](../apps/proxy/main.go) limits each attempt to 1.2 s
and the entire read to 2.5 s. Automatic modes completed all 4,800 reads
across both fault types, including 154 successful retries. In fixed mode
the proxy could only wait for Flask. All 1,103 losses in the revised
campaign were HTTP 503 responses in that mode.

## Workload

- Three repetitions per combination of policy and fault. We restarted the
  proxy before each trial and waited for the configured variants to qualify.
- One new request every 50 ms for 20 s, even with earlier reads outstanding.
  Each run had 400 reads, a fresh connection per read and a 3 s deadline.
- We identified the active implementation from the health endpoint. We
  stopped or paused its container 4.225, 4.875 or 5.525 s after the start
  of load and requested restart or resume six seconds later.
- Compose used a temporary 24 °C reference and limits of 0.5 CPU and
  128 MiB per container. The test instances had rate limiting disabled.
  We counted each client outcome once, including retries.
- Three control runs without an injected fault returned all 1,200 expected
  responses on the first attempt.

## Reading the CSVs

| Column | Start | End |
| --- | --- | --- |
| `detection_ms` | Docker fault event | Proxy emits `backend_down` |
| `route_change_ms` | Docker fault event | Proxy changes route, including `none` in fixed mode |
| `first_correct_ms` | Docker fault event | First correct response to a read started after the event |
| `readmission_after_restore_ms` | Restart or resume event | Two consecutive successful probes make the variant eligible |

The clocks belong to the same host. The interval to the first correct
response includes the wait for the next request. Differences smaller than
50 ms are difficult to resolve at this sampling rate. An eligible variant
may have to wait for a future rotation to receive traffic again.

<details>
<summary>Initial campaign and error breakdown</summary>

| Fault | Mode | Correct | HTTP 503 | Timeouts | Lost | First correct | Eligible again |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Crash | Fixed Flask | 592 | 608 | 0 | 608 (50.7%) | 10.203 s | 4.021 s |
| Crash | `round-robin` | 1,200 | 0 | 0 | 0 (0.0%) | 36.0 ms | 3.989 s |
| Crash | `random` | 1,200 | 0 | 0 | 0 (0.0%) | 32.4 ms | 3.224 s |
| Stall | Fixed Flask | 747 | 312 | 141 | 453 (37.8%) | 7.560 s | 1.504 s |
| Stall | `round-robin` | 1,059 | 0 | 141 | 141 (11.8%) | 2.354 s | 1.464 s |
| Stall | `random` | 1,060 | 0 | 140 | 140 (11.7%) | 2.360 s | 1.553 s |

![Initial losses by HTTP status and client timeout](failover.svg)

We observed 5,858 correct responses, 920 HTTP 503 responses and 422
timeouts. There were no incorrect means, cache responses or HTTP 429s.
The six automatic retries after crashes succeeded.

</details>

## Monitoring evidence

We replayed 36 routing events from each campaign with `wazuh-logtest`.
Per campaign, 12 failovers matched rule 100313, six losses of all routes
matched 100314 and 18 recoveries matched 100312. Replay verifies rule
classification. A [separate K3s incident](monitoring.md) established delivery
to the Wazuh index.
