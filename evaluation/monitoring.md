# Monitoring and incident correlation

[Dashboard and alert rules](../monitoring/README.md) · [Trace a request](../infra/incus/README.md#trace-a-request)

The lab records route changes in the proxy log and forwards them through
the Wazuh agent. Prometheus evaluates rates over sampling windows. We
checked these paths separately.

## Failover and recovery in Wazuh

On 29 December 2026 we correlated events from proxy `814de34a4454` in
random mode with records from the `k3s-node1` agent in the Wazuh index.
We matched the event time, pod, source and destination.

| Event | Proxy UTC | Wazuh UTC | Rule | Level | Group |
| --- | --- | --- | ---: | ---: | --- |
| Scheduled switch from Flask to Go | 18:33:53.243 | 18:33:54.441 | 100311 | 3 | `operations` |
| Go unavailable, failover to Flask | 18:33:55.037 | 18:33:56.430 | 100313 | 8 | `incidents` |
| Go eligible again | 18:34:07.658 | 18:34:08.420 | 100312 | 5 | `operations` |

The Wazuh timestamp records alert generation. Index search latency was
not measured. Go remained ineligible for 12.621 s. The read that hit a
transport failure kept its request ID through the retry on Flask and
completed in 11.246 ms. All 20 observed reads returned HTTP 200, including
12 while Go was out of rotation.

In an earlier attempt with Rust, the terminating pod kept answering until
a scheduled change. That run produced 17 HTTP 200s and no detected failure.
For the Go trial we used a one-second termination grace period and requested
restoration 9.16 s after the start of the operation.

## HTTP 429 attribution

During the combined failure trials the original alert fired twice even
though the proxies recorded 198 HTTP 200 responses. The forwarded
`analytics_requests_total` counter changed from zero to two when Go
became active. Go already had those two rejections. Prometheus interpreted
the switch as an increase.

We changed the alert to use `mtd_rate_limit_rejections_total` on the proxy,
with one time series per backend. The proxy exports inactive variants too.

- **Isolated Compose comparison.** The previous rule fired on two switches
  to Go without new rejections. The revised rule stayed inactive on both.
  Of 54 generator requests, 53 returned HTTP 200 and one returned HTTP 429.
  The revised rule attributed it to Go even after the route changed to Rust.
- **K3s observation.** Four automatic rotations produced 95 HTTP 200s.
  The old counter jumped twice. The revised per-backend counters stayed at
  zero and no new alert fired.

## Alertmanager delivery and resolution

In a separate K3s run, four successful queries preceded a single Rust
rejection. The proxy recorded request `d15115a027d14af98f35544530dd6e3f`
with one attempt. The [incident trace](../docs/architecture.md#locating-a-rejection)
identifies its Service and worker.

| UTC | Prometheus | Alertmanager |
| --- | --- | --- |
| 19:19:15 | Inactive at start | No active warning |
| 19:19:33 | Pending for Rust | No delivery yet |
| 19:19:47 | Firing | Active, fingerprint `616890966e9a23cd` |
| 19:20:17 | Inactive | Resolved counter increased from 106 to 107 |

Delivery took about 32 s after the HTTP 429. Resolution followed about
30 s later. The `discard` receiver ended this warning at Alertmanager.
The client-impact rule did not fire. This run establishes neither email
delivery nor resolution in Wazuh.

## Correlation by replica

On 29 December we sent 24 pairs of concurrent requests through proxy
`f345da188066` in random mode with the normal quota. Each of the 48
responses returned HTTP 200 and 25.42 °C. We matched each ID to the proxy
and Storage logs and compared the reported UID and digest to K3s metadata.

| Implementation | Digest prefix | Pod suffix and number of reads | Total |
| --- | --- | --- | ---: |
| Flask | `363a025bae4e` | `b7z6k` (12), `26d5l` (8) | 20 |
| Go | `93f959d4ff84` | `9xjx4` (11), `j4jzf` (11) | 22 |
| Rust | `ddf5c166ebf8` | `n82jz` (3), `phpn7` (3) | 6 |

For example, Storage logged `eef41d465ce1433522d406dced8b3ca9` at
19:34:27.324 UTC. The proxy completed the response at 19:34:27.328 UTC.
The Flask pod ended in `26d5l` and had UID
`7fd027c6-228e-4cb4-a88c-5ba18745c6f2`. A recreated pod gets a new UID.

An earlier run exposed interleaved JSON output under concurrent writes.
After serializing Storage log writes we checked 240 distinct JSON records
from 240 reads with 12 local clients before repeating the K3s run.

## Client validation

On 30 December, client `03b9592c30cf` and proxy `5a34ce4bcd68` matched
44 checks to proxy and Storage logs by full request ID. Flask served 12,
Go 13 and Rust 19. All observed and expected means were 25.42 °C.
A manual read had no matching client verdict.

![A separate Grafana request showing a Rust pod, matching Storage ID and client check](figures/request-trace.png)

The screenshot shows a separate routine monitoring request on 31 December.
**ID matched** means Storage acknowledged the same request ID. **Passed**
means the monitoring client confirmed the mean. The digest comes from
the configured route. The dashboard does not verify signatures per request.
