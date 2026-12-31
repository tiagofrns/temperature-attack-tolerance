# Docker Compose

Run all commands from the repository root on Linux x86-64. The local stack
has its own SQLite volume and no dependency on the Incus network. It uses
loopback ports 5003 (proxy), 9090 (Prometheus) and 9093 (Alertmanager).
The last two ports are only needed for monitoring.

## Flask only

Install Docker with the Compose plugin, Bash, curl and Go 1.22 or later.
Docker builds one Python image for the pipeline, Flask and monitoring.
The proxy build script compiles a static Go binary on the host.

```bash
docker compose build storage
./apps/proxy/build.sh
docker compose up -d --wait proxy sensor
curl -i http://127.0.0.1:5003/average
docker compose logs --tail=10 proxy
```

The sensor updates the mean over time. A successful response before the
first write can contain `"average_temperature": null`. Use `docker compose down`
to stop this configuration and keep its volumes.

## Three implementations

Build the Python and proxy images above first. The native variants require
Go and a current Rust toolchain managed by rustup. The [build script](../../apps/analytics/build.sh)
uses Cargo's lock file and the x86-64 Linux musl target.

```bash
rustup target add x86_64-unknown-linux-musl
./apps/analytics/build.sh
MTD_MODE=round-robin docker compose -f compose.yaml -f infra/compose/variants.yaml up -d --wait proxy sensor
```

Keep both Compose files in all commands for this configuration. To change
the policy, repeat the start command with one of the following prefixes.

| Environment | Selection |
| --- | --- |
| `MTD_MODE=round-robin` | Cycle through healthy routes every 30 s |
| `MTD_MODE=random` | Choose another healthy route after 20 to 40 s |
| `MTD_MODE=static ANALYTICS_BACKEND=rust` | Keep Rust fixed. Also accepts `flask` or `go` |

Switching mode recreates the local proxy and can interrupt reads. A timer
rotation within the same mode leaves the process running.

```bash
curl -i http://127.0.0.1:5003/average
curl -fsS http://127.0.0.1:5003/metrics | grep '^mtd_'
docker compose -f compose.yaml -f infra/compose/variants.yaml logs --tail=20 proxy
```

## Monitoring and shutdown

For the Flask-only stack, `docker compose up -d --wait` starts the client,
exporters, Prometheus, Alertmanager and a local webhook receiver alongside
the application. With the variants enabled, use the same mode as at startup.

```bash
MTD_MODE=round-robin docker compose -f compose.yaml -f infra/compose/variants.yaml up -d --wait
```

Check [Prometheus targets](http://127.0.0.1:9090/targets) and
[Alertmanager](http://127.0.0.1:9093/). See [monitoring](../../monitoring/README.md)
for queries and sampling intervals. The signed release checks, Wazuh and
the provisioned Grafana dashboard use the [K3s lab](../incus/README.md).

```bash
docker compose -f compose.yaml -f infra/compose/variants.yaml down
```

This keeps the measurements and monitoring volumes.
