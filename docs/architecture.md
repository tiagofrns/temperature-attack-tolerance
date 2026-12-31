# Temperature service architecture

A sensor sends readings to Ingestion. Storage commits them to SQLite and
provides the sum and count through `GET /stats`. The client calls a single
endpoint, `GET /average`, regardless of which Analytics version serves it.

```mermaid
flowchart LR
    Client["Monitoring client"] -->|"/average"| Proxy["MTD proxy"]
    Proxy --> Flask["Flask"]
    Proxy --> Go["Go"]
    Proxy --> Rust["Rust"]
    Flask -->|"/stats"| Storage["Storage / SQLite"]
    Go -->|"/stats"| Storage
    Rust -->|"/stats"| Storage
    Client -. "Reference checks" .-> Storage
    Sensor --> Ingestion --> Storage
    Grafana -->|"/mtd"| Proxy
    Grafana --> Prometheus
    Prometheus -->|"/metrics"| Proxy
    Prometheus --> Alertmanager
    Alertmanager -->|"Selected alerts via bridge"| Wazuh
    Proxy -. "Worker logs via agent" .-> Wazuh
```

In K3s the client uses `analytics:5003` in `core`. This DNS alias resolves
to `mtd.proxy.svc.cluster.local`. External clients use NodePort 30503 on the
same Service. The proxy selects an implementation. The Kubernetes Service
for that release distributes **connections** across ready replicas. Reusing
a connection can send multiple reads to one pod.

[Compose](../infra/compose/README.md) exposes the proxy on loopback port
5003, with separate storage and a local alert receiver. The [Incus lab](../infra/incus/README.md)
adds image admission, Grafana and Wazuh.

## HTTP interface

| Endpoint | Meaning |
| --- | --- |
| `GET /average` | Return a mean and log the route, HTTP status, duration and request ID |
| `GET /healthz` | Report the last probe state. Return 503 without an eligible route |
| `GET /livez` | Check that the Go proxy process is alive |
| `GET /metrics` | Combine proxy counters with metrics from the active variant. Without a route, only proxy metrics are available |
| `GET /mtd` | Authenticated request and route history for the configured Grafana dashboard |

[Flask](../apps/analytics/flask/analytics.py), [Go](../apps/analytics/go/main.go)
and [Rust](../apps/analytics/rust/src/main.rs) divide `sum_temperature` by
`measurements` and round to two decimal places. They follow Python's binary
floating-point reference, including ties to even. For example, 2.675 rounds
to 2.67 and 1.375 to 1.38.

| Condition | Analytics response |
| --- | --- |
| Valid aggregate | 200 with `average_temperature`, `cached`, `cache_fallback`, `protection_mode` and `stats_age_seconds` |
| No readings yet | 200 with a null mean |
| Invalid or unavailable aggregate and no usable cached value | 502 |
| Per-IP limit reached | 429 |

The default limit is five requests per second per peer IP per process.
Clients behind the proxy share its peer address. Wazuh can enable caching
through a time-limited authorization on the worker. Each process can reuse
a result for 5 s, or up to 10 s if refresh fails or is in progress. The
maximum authorization lifetime is 60 s. Limits and cached values are local
to each process.

## Rotation and recovery

The [selector](../apps/proxy/rotation.go) holds one active route per proxy
process. A scheduled switch changes the destination of new reads. An
in-flight read keeps its connection unless the attempt fails.

| Mode | Selection | Loss of the active variant |
| --- | --- | --- |
| `static` | Only the configured implementation | Wait for that implementation to recover |
| `round-robin` | Flask, Go, Rust every 30 s, skipping unavailable variants | Select an eligible alternative |
| `random` | Choose a healthy initial route and then a different eligible variant every 20 to 40 s | Select an eligible alternative |

If only one healthy variant remains, automatic modes keep it active. If
none remain, the proxy returns HTTP 503 to new reads and continues probing.
Kubernetes readiness can also remove the proxy from the Service endpoints.

- [Health probes](../apps/proxy/health.go) run in parallel every 2 s with
  a 1.5 s budget per variant. Two consecutive successful probes establish
  eligibility. Startup and recovery include a numerical check against
  stable Storage snapshots. Eligible variants repeat it about every 10 to
  12 s. These functional checks consume request quota.
- A failed health probe, transport error, invalid result or incorrect
  uncached mean against stable data can remove a variant. A changing
  reference, a 429 or an older cached mean makes the check inconclusive.
  An inconclusive result cannot establish recovery.
- The [request handler](../apps/proxy/main.go) allows 1.2 s per attempt
  and 2.5 s overall. Before sending the response, an automatic mode may
  retry once on another eligible variant using the same request ID. The
  client deadline is 3 s. The proxy forwards a 429 without retrying.
  Client cancellation does not count as a backend fault.
- Events `backend_down`, `backend_ready` and `route_change` distinguish
  startup, timer expiry, failover and recovery. Periodic checks leave a
  window in which a wrong value can reach a client.

## Tracing a request

The proxy generates `X-Request-ID` and returns `X-MTD-Backend`. Analytics
forwards the ID to Storage for fresh reads. A Storage acknowledgement
includes `X-Storage-Request-ID` and `X-Storage-Pod`. The proxy logs the
responding pod name and UID, together with the digest configured for the
route. A retry can leave more than one Storage entry for the same ID.

A monitoring client reads `/stats` before and after each query. A change
in count or sum makes the reference inconclusive. The client reports the
comparison by full request ID. A manual curl request has no client verdict.
The [dashboard](../monitoring/README.md) shows the final responding pod.
It reads the acknowledgement from the proxy, not the Storage logs.

### Locating a rejection

On 29 December 2026, Prometheus reported a Rust rejection at the proxy entry
point. We matched the timestamp and backend to the HTTP 429 log and checked
the Service endpoints against K3s. One alert can cover several requests.

| Field | Recorded value |
| --- | --- |
| Physical site | Local laboratory, one host with Incus |
| Scrape target | `k3s-master.incus:30503` |
| Worker | `k3s-node1` |
| Namespace and Service | `analytics/rust-b5442d036e1a` |
| Pod | `rust-b5442d036e1a-85f9548d9f-84q6k` |
| Digest prefix | `sha256:b5442d036e1a` |
| Request | `d15115a027d14af98f35544530dd6e3f` |

Service names contain the implementation and the first 12 digest digits.
The release process uses the full digest. For past incidents, use the pod
UID in the [request log](../infra/incus/README.md#trace-a-request).
An EndpointSlice describes current endpoints and a recreated pod has a
new UID.

## Release boundary

The lab operator approves each changed image, administers the cluster and
investigates alerts. The build and signing containers share a physical
host. Sigstore on `k3s-security` verifies signatures during admission in
`analytics` and `proxy`. The original `core` namespace is outside this policy.
The [release script](../supply-chain/README.md) verifies the calculation
before switching routes. The proxy sends no admission requests while
rotating among running implementations.

A faulty Analytics release can affect one route. A faulty proxy or an
incorrect shared Storage aggregate can affect all three. A host failure
can stop the whole service. See the [combined failure results](../evaluation/publication.md#concurrent-failures).
