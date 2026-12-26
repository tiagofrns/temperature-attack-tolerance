# Monitoring and verification

## Incus and K3s

Use `python3 monitoring/check.py --incus` from the repository root for the
recovered cluster. The check queries the lab Prometheus at `10.171.72.21:9090`.
It expects eight targets, four application health probes, the Kubernetes
resource exporter, a fresh client measurement and agreement with Storage.
The recovered database is separate from the Compose reference dataset.

In Incus the scrape interval is 15 seconds. The command `./lab integrar` selects
`AnalyticsWrongAverage`, `ClientStalled`, `ClientRequestFailed` and
`ClientValidationUnavailable` from [alerts.yml](alerts.yml). These are visible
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
Storage. Use the fixed experiment below for comparisons. The client is a probe,
not a load generator. Compare throughput at controlled offered loads separately.

Each application container serves its own resource counters on internal port
8001, reading its private cgroup v2. The CPU counter is cumulative. Memory includes
cache and is not directly comparable with the previous Kubernetes working set.
Missing counters set `resource_collection_up` to zero. No Docker socket or host
filesystem mount is needed.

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
enabled by default. Change the budget or disable it explicitly for a controlled
capacity experiment. Record the setting in each run. These alternatives apply
to the live project and recreate only the affected services.

```sh
ANALYTICS_RATE_LIMIT_PER_SECOND=20 docker compose up -d analytics
ANALYTICS_RATE_LIMIT_ENABLED=false docker compose up -d analytics
CLIENT_INTERVAL_SECONDS=1 docker compose up -d client
docker compose up -d analytics client
```

The final command restores defaults if the shell and `.env` contain no overrides.
The original `AnalyticsClientImpact` rule requires repeated HTTP 429 responses
and mean client latency above 100 ms. A separate rule reports rate limiting
alone. Both route to the local webhook, without activating the Project 1 cache.

## Reproduce the 24 °C reference check

Run all commands from the repository root. The two projects use the same host
ports, so stop the live project first. Their named volumes are separate.
Reference Storage seeds 20, 24 and 28 °C in a temporary SQLite database, rejects
writes and runs without the random sensor. Its client expects 24 °C without
querying Storage. The original sensor dataset is preserved.

```sh
docker compose down
docker compose -f compose.yaml -f compose.reference.yaml up -d --wait
python3 monitoring/check.py --reference
```

To test detection, redirect only the monitoring client to an internal HTTP stub
that returns 95 °C with status 200. The real Analytics endpoint continues to
return 24 °C. Watch for `AnalyticsWrongAverage` and a JSON notification with
`status` set to `firing`. Allow a few scrape and evaluation intervals.

```sh
docker compose -f compose.yaml -f compose.reference.yaml -f tests/compose.mismatch.yaml up -d --wait fixture client
docker compose -f compose.yaml -f compose.reference.yaml logs -f alert-receiver
```

Stop following logs with Ctrl+C. Restore the client, wait for the notification
with status `resolved` and return to the live project. Compose may report the
temporary fixture as an orphan until the three-file teardown.

```sh
docker compose -f compose.yaml -f compose.reference.yaml up -d --no-deps client
python3 monitoring/check.py --reference --wait 90
docker compose -f compose.yaml -f compose.reference.yaml logs alert-receiver
docker compose -f compose.yaml -f compose.reference.yaml -f tests/compose.mismatch.yaml down
docker compose up -d --wait
python3 monitoring/check.py
```

[Recorded webhook events](evidence/reference-alert.json) contain only the
mismatch notifications from a local run. The alert covers the last 60 seconds
of the current client process. Recreating the client resets its gauges, so a
resolution can arrive earlier. Check the subsequent measured value as well.
This fixture exercises monitoring only. No image verification or service
rotation is performed.
