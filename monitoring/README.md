# Monitoring and verification

## Incus and K3s

Use `python3 monitoring/check.py --incus` from the repository root for the
recovered cluster. The check queries the lab Prometheus at `10.171.72.21:9090`.
It expects eight targets, four application health probes, the Kubernetes
resource exporter, a fresh client measurement and agreement with Storage.
Each environment has its own SQLite database.

In Incus the scrape interval is 15 seconds. The command `./infra/incus/integrar` selects
`AnalyticsWrongAverage`, `ClientStalled`, `ClientRequestFailed` and
`ClientValidationUnavailable` from [alerts.yml](config/alerts.yml). These are visible
in [Prometheus](http://10.171.72.21:9090/alerts). The existing Wazuh bridge
handles only `AnalyticsClientImpact` and `DNSPolicyRejections`.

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
the native services, filtering by `app="analytics-go"` or `app="analytics-rust"`.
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
| Changes per reason | `sum by (reason) (increase(mtd_route_changes_total[5m]))` |

## Queries

Use the [Prometheus query page](http://127.0.0.1:9090/query). The histogram
quantiles are estimates. Allow enough observations before interpreting them.

| Observation | PromQL |
| --- | --- |
| Outcomes over five minutes | `sum by (outcome) (increase(client_requests_total[5m]))` |
| Observed and expected mean | `{__name__=~"client_(observed\|expected)_temperature_celsius"}` |
| Client p95 in seconds | `histogram_quantile(0.95, sum by (le) (rate(client_request_duration_seconds_bucket[5m])))` |
| Responses per second by status | `sum by (status) (rate(analytics_requests_total[1m]))` |
| CPU in cores per service | `sum by (service) (rate(container_cpu_usage_seconds_total[1m]))` |
| Memory in MiB | `container_memory_current_bytes / 1024 / 1024` |
| Probe health | `service_up` |
| Configured requests per second, zero if disabled | `analytics_rate_limit_per_second` |

## Rate limit and client interval

The original five requests per second per IP per Analytics process remain
enabled by default. All three implementations use the proxy peer address as their limiter key, so clients sharing a proxy share a budget. Change the budget or disable it explicitly for a controlled
capacity experiment. Record the setting in each run. These alternatives apply
to the live project and recreate only the affected services.

```sh
ANALYTICS_RATE_LIMIT_PER_SECOND=20 docker compose up -d analytics-flask
ANALYTICS_RATE_LIMIT_ENABLED=false docker compose up -d analytics-flask
CLIENT_INTERVAL_SECONDS=1 docker compose up -d client
docker compose up -d analytics-flask proxy client
```

The final command restores defaults if the shell and `.env` contain no overrides.
The original `AnalyticsClientImpact` rule requires repeated HTTP 429 responses
and mean client latency above 100 ms. A separate rule reports rate limiting
alone. Both route to the local webhook, without activating the Project 1 cache.
