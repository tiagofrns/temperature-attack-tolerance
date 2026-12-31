# Attack tolerance for a temperature monitoring service

This service extends [Temperature monitoring and security](https://github.com/tiagofrns/containerized-threat-monitoring).
Clients still use `GET /average` to read the mean temperature.

- **Moving Target Defense (MTD).** A Go proxy rotates among Flask, Go and
  Rust implementations of Analytics. In either automatic mode, it can retry
  a failed read on a healthy alternative.
- **Supply chain security.** On K3s, Sigstore checks Cosign signatures at
  admission. Before routing traffic to a new release, the deployment script
  checks its answer against the mean computed from Storage.

```text
Sensor -> Ingestion -> Storage (SQLite)
                            ^
                            | /stats
Client -> MTD proxy -> Analytics (Flask, Go or Rust)
```

[Architecture](docs/architecture.md) · [Demonstration](docs/demonstration.md) · [Monitoring](monitoring/README.md) · [Results and data](evaluation/README.md)

## Run locally

Use Linux x86-64, Docker with Compose v2 or later, Go 1.22 or later, and
a current Rust toolchain with rustup. Run from the repository root.
This starts all three implementations with a local database.

```bash
rustup target add x86_64-unknown-linux-musl
docker compose build storage
./apps/proxy/build.sh
./apps/analytics/build.sh

MTD_MODE=round-robin docker compose -f compose.yaml -f infra/compose/variants.yaml up -d --wait proxy sensor
curl -i http://127.0.0.1:5003/average
```

Read `X-MTD-Backend` and `X-Request-ID` in the response. Repeat the request
after 30 seconds to see the next healthy implementation. The mean is `null`
until the sensor writes its first reading.

```bash
docker compose -f compose.yaml -f infra/compose/variants.yaml down
```

The [Compose guide](infra/compose/README.md) includes a Flask-only start,
the other routing modes and local monitoring. The [Incus lab](infra/incus/README.md)
runs K3s, the private registry, Sigstore, Grafana and Wazuh. It requires the
existing lab infrastructure.

## Review the experiments

| Question | Implementation | Recorded results |
| --- | --- | --- |
| Which implementation handled a request? | [Routing and health checks](docs/architecture.md) | [Request tracing and alerts](evaluation/monitoring.md) |
| What if the active backend stops responding? | [Proxy](apps/proxy/) | [Crashes, stalls and retries](evaluation/failover.md) |
| Can a signed image return a wrong result? | [Release checks](supply-chain/README.md) | [Admission, rollback and verifier outages](evaluation/publication.md) |
| How does replication affect latency? | [Analytics variants](apps/analytics/) | [Round-robin and random](evaluation/scaling-random.md) |

The [evaluation](evaluation/README.md) includes the data behind the report.
To recompute the baseline percentiles and check the recorded totals offline,
run `python3 evaluation/verify.py`. Only the Python 3 standard library is needed.

## AI usage

We used OpenAI Codex to assist with implementation, lab configuration,
troubleshooting, analysis of recorded measurements and technical writing.
The repository distinguishes observations from the lab, checks on saved
data and limitations of the experiments.
