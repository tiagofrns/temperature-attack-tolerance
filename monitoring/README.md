# Monitoring and verification

[Grafana](#grafana) · [Client checks](#client-checks) · [Wazuh](#wazuh-alerts) · [Prometheus queries](#queries) · [Recorded events](../evaluation/monitoring.md)

## Grafana

Start the [configured K3s lab](../infra/incus/README.md), then run the
following command from the repository root. The dashboard requires
Python 3, OpenSSL and Docker Compose on the Ubuntu host.

```bash
./monitoring/grafana/start
```

Open the [request flow](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light).
The startup script reads the existing `proxy/mtd-dashboard` credential,
checks access to NodePort 30503 and provisions the dashboard. Grafana listens
on `127.0.0.1:3000`. Local viewers can query its data sources. The connection
to K3s uses HTTP on the private network. Keep the ports private. The local
administrator password stays in the ignored `grafana/.env` file.

| View | What it shows |
| --- | --- |
| **Requests** | Select a row to see the full ID, pod name and UID, configured image digest, Storage acknowledgement and client verdict. An arrow marks a retry. The row identifies the final responding pod. |
| **Rotations** | Source, destination, timestamp and reason for each change. The proxy retains 180 reads and 24 changes in memory until restart. |
| **Supply chain** | **Deployed images** shows the last check per running image. **Security tests** compares expected and observed decisions for isolated candidates. Allow one scrape interval after a [release check](../supply-chain/README.md). |

The top label shows the current image even when an older request is
selected. **Back to live** resumes the latest view. Every 2 s the Infinity
data source queries the proxy's authenticated `/mtd` endpoint. Business Text
renders the result. Refreshing this view does not send an `/average` request.

**ID matched** means Storage returned the request ID and its pod name.
**Unconfirmed** indicates a fresh read without that acknowledgement. **Cache**
and **Fallback** identify cached responses, while **Skipped** marks a quota
rejection. Use the [logs](../infra/incus/README.md#trace-a-request) for
independent confirmation.

### Client checks

The monitoring client reads Storage before and after each query. With
stable data, it compares the mean calculated from the sum and count to the
response. The proxy joins the final result by full `X-Request-ID` through
the internal `client-validation` Service. Only the last 180 checks with IDs
are retained in memory. IDs stay in logs and out of Prometheus labels.

| Check | Interpretation |
| --- | --- |
| Pass | The observed mean agrees with the reference rounded to two decimal places |
| Fail | Wrong mean, invalid response or HTTP error |
| N/A | Missing data, changed data or an unavailable reference |
| No verdict | No matching client check, as with a manual request, or the client is unavailable |

### Reading the graphs

Prometheus scrapes K3s every 15 s. The dashboard shows a five-minute window.

- **Active backend** shows the variant seen at each scrape. Use the rotation
  log for switches between samples.
- **Client latency** uses a one-minute mean and a histogram estimate of p95.
  Timing includes the proxy request and excludes reference reads.
- **Temperature** shows the last sampled client check. To inspect one
  specific read, select it in **Requests**.
- **Requests and errors per second** counts each completed read once, including
  retried reads. HTTP errors and client failures can overlap. Do not add them.
- **CPU and RAM** show millicores and working set in MiB. Analytics includes
  every replica of all three implementations.

To modify the dashboard, edit [panel.js](grafana/panel.js) or
[panel.css](grafana/panel.css), run `python3 monitoring/grafana/dashboard.py`,
then refresh after provisioning. To stop only Grafana, use
`docker compose -f monitoring/grafana/compose.yaml stop`.

## K3s checks

`python3 monitoring/check.py --incus` expects eight Prometheus targets,
four health probes, the Kubernetes resource exporter, a fresh client
measurement and agreement with Storage. The lab [Prometheus](http://10.171.72.21:9090/alerts)
and Compose instances use different databases and scrape intervals.

The [client updater](../infra/incus/update-client) installs
`AnalyticsWrongAverage`, `ClientStalled`, `ClientRequestFailed` and
`ClientValidationUnavailable` from [alerts.yml](config/alerts.yml).
It updates both HTTP 429 rules while keeping the existing labels and
15 s hold time. The Incus bridge forwards `AnalyticsClientImpact` and
`DNSPolicyRejections` to Wazuh. A proxy without the per-backend rejection
counter fails the monitoring check.

## Wazuh alerts

In [Wazuh](https://10.171.72.186/), select the run interval and filter by
`rule.groups:incidents`, `rule.groups:security_tests` or `rule.groups:operations`.
Add `AND rule.groups:monitoring` to narrow the results.

| Group | Event | Level | Rule |
| --- | --- | ---: | --- |
| `security_tests` | Expected rejection | 3 | 100301 |
| `security_tests` | Unexpected or incomplete result | 5 | 100302 |
| `operations` | Approved image activated | 3 | 100304 |
| `operations` | Scheduled switch | 3 | 100311 |
| `operations` | Variant eligible again | 5 | 100312 |
| `incidents` | Failover or loss of an alternative | 8 | 100313, 100315 |
| `incidents` | Missing signature | 10 | 100305 |
| `incidents` | Unauthorized signature or incorrect mean | 12 | 100306, 100307 |
| `incidents` | No eligible route | 14 | 100314 |

The worker agent collects `mtd_routing` events. Release decisions reach the
monitoring agent as `image_release` events. Both paths operate independently
of Alertmanager. The [rules](../supply-chain/setup/wazuh.xml) use `kind`
to keep test failures separate from incidents. A successful verification
of an existing release does not announce another approval.

A successful `./supply-chain/release check` should generate four events
for rule 100301. If a record is missing from the dashboard, compare the
manager's `/var/ossec/logs/alerts/alerts.json` with the indexer status.

## Docker Compose measurements

Prometheus scrapes every five seconds. The health exporter checks the
Ingestion TCP listener, Storage statistics and the Analytics health endpoint.
The last acknowledged sensor write provides a separate end-to-end write signal.
Health checks leave the Analytics request budget untouched.

The client reads `/average` every two seconds after the previous probe finishes.
It records the request duration even on failure. In live mode it reads
`/stats` before and after each request. When both snapshots agree, it calculates
the expected mean from the count and sum, rounded to two decimal places. This
assumes trustworthy Storage and append-only measurements. It cannot establish
the physical accuracy of a sensor.

| Client outcome | Meaning |
| --- | --- |
| `success` | Numeric response matches the expected mean |
| `wrong_average` | HTTP 200 with a numeric result that disagrees with the reference |
| `invalid_response` | Malformed payload, missing field, non-finite value or unexpected null |
| `no_data`, `data_changed`, `reference_unavailable` | Inconclusive check, excluded from verified successes |
| `http_error`, `timeout`, `connection_error` | Request failed |

The two additional Storage reads are outside the latency timer but add work to
Storage. The monitoring client measures availability and accuracy at a low request rate.

The client, health checks and Prometheus use the Go proxy at `analytics:5003`.
It forwards `/metrics` from the selected implementation. In Compose the resource
job continues to scrape the Python service at `analytics-flask:8001` even when
the Go or Rust variant serves the requests. Use the K3s resource exporter for
the native services, filtering by `app="go"` or `app="rust"` in `namespace="analytics"`.
Counters and cache state belong to individual processes. Changing targets
can reset a series or cause a jump in an aggregated rate.

Each Python application container serves its own resource counters on internal port
8001, reading its private cgroup v2. The CPU counter is cumulative. Memory includes
cache and is not directly comparable with the previous Kubernetes working set.
Missing counters set `resource_collection_up` to zero. No Docker socket or host
filesystem mount is needed.

## Proxy rotation

The proxy adds the following series to `/metrics`. Use the JSON `route_change` events for the exact sequence between scrapes. Each process starts its own counters. The proxy also makes functional probes, so aggregate backend request counts include probes.

| Question | PromQL |
| --- | --- |
| Selected policy | `mtd_mode == 1` |
| Current route | `mtd_backend_active == 1` |
| Ready implementations | `sum(mtd_backend_healthy)` |
| Estimated HTTP 429 responses per backend in the last minute | `sum by (backend) (increase(mtd_rate_limit_rejections_total{job="analytics"}[1m]))` |
| Changes per reason | `sum by (reason) (increase(mtd_route_changes_total[5m]))` |

## Queries

Use the [Prometheus query page](http://127.0.0.1:9090/query). The histogram
quantiles are estimates. Allow enough observations before interpreting them.

| Observation | PromQL |
| --- | --- |
| Outcomes over five minutes | `sum by (outcome) (increase(client_requests_total[5m]))` |
| Observed and expected mean | `{__name__=~"client_(observed\|expected)_temperature_celsius"}` |
| Client p95 in seconds | `histogram_quantile(0.95, sum by (le) (rate(client_request_duration_seconds_bucket[5m])))` |
| Responses per second by status (fixed backend only) | `sum by (status) (rate(analytics_requests_total[1m]))` |
| CPU in cores per service | `sum by (service) (rate(container_cpu_usage_seconds_total[1m]))` |
| Memory in MiB | `container_memory_current_bytes / 1024 / 1024` |
| Probe health | `service_up` |
| Configured requests per second, zero if disabled | `analytics_rate_limit_per_second` |

## Rate limit and client interval

The original five requests per second per IP per Analytics process remain
enabled by default. All three implementations use the proxy peer address as their limiter key, so clients sharing a proxy share a budget. Change the budget or disable it explicitly for a controlled
capacity experiment. Record the setting in each run. These alternatives apply
to the running Compose stack and recreate only the affected services.

```sh
ANALYTICS_RATE_LIMIT_PER_SECOND=20 docker compose up -d analytics-flask
ANALYTICS_RATE_LIMIT_ENABLED=false docker compose up -d analytics-flask
CLIENT_INTERVAL_SECONDS=1 docker compose up -d client
docker compose up -d analytics-flask proxy client
```

The final command restores defaults if the shell and `.env` contain no overrides.
The proxy counts HTTP 429 responses on `/average` against the backend that
answered the request. It exports every configured backend on each scrape,
including inactive ones. Direct requests to a pod and internal probes are
outside this counter. The forwarded `analytics_requests_total` series belongs
to the current backend and can jump on rotation.

`AnalyticsRateLimitRejections` identifies the backend with a new rejection.
`AnalyticsClientImpact` sums the increases across backends and also requires
an estimated five or more rejections in one minute, mean client latency above
100 ms and the existing client and service checks. Only the latter HTTP 429
rule is forwarded to Wazuh in Incus. Compose uses a local webhook.
