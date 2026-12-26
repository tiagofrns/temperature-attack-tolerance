# SSLE Project 2 | Attack Tolerance in Temperature Monitoring

This project explores how a temperature monitoring service can keep serving
correct readings while switching between implementations and rejecting
untrusted container updates. This is the second project for Large-Scale
Systems Security (SSLE).

## Monitored baseline

The sensor, Ingestion, SQLite Storage, Flask Analytics and monitoring extend
[Project 1](https://github.com/tiagofrns/containerized-threat-monitoring).
The [Incus laboratory](infra/incus/README.md) runs the Project 2 Analytics and
validation client on the recovered K3s cluster. Docker Compose provides a
standalone environment for development and fixed-data experiments.

```text
Sensor -> Ingestion -> Storage <- Analytics <- Client
                          ^                      |
                          +--- reference reads --+

Prometheus -> Alertmanager -> selected Wazuh responses (Incus)
                           -> local notification log (Compose)
```

## Existing Incus laboratory

From the repository root, use `./lab estado` to see which components are running.
Use `./lab verificar` to check the full stack, including the deployed images,
observed and expected mean, eight Prometheus targets, Wazuh and the SQLite volume.
The [lab guide](infra/incus/README.md) covers startup and shutdown.

After changing Analytics or the client, run `./lab integrar` to update the two
K3s deployments and the four client alert rules. The command uses the local
Docker image and compares the deployed Python sources with this checkout.
It preserves the original Storage, Ingestion, registry, DNS, mail and monitoring
services. The recovery scripts in `infra/incus/install/` are for the existing lab.

| Running in Incus | Local link |
| --- | --- |
| Analytics | [Average](http://10.171.72.74:30503/average) |
| Prometheus | [Targets](http://10.171.72.21:9090/targets) |
| Wazuh | [Dashboard](https://10.171.72.186/) |

## Standalone Docker Compose

Use Linux with Docker Compose and cgroup v2. From the repository root run

```sh
docker compose build storage
docker compose up -d --wait
python3 monitoring/check.py
```

The check waits for scrapes and verifies the client, sensor, probes, resource
counters and alert state. Python 3 on the host needs no extra packages.
Only these endpoints are published, all on the loopback interface.

| Endpoint | Purpose |
| --- | --- |
| [Analytics](http://127.0.0.1:5003/average) | Current mean in °C, initially null until the first reading |
| [Prometheus targets](http://127.0.0.1:9090/targets) | Nine live targets, including the four application containers |
| [Prometheus alerts](http://127.0.0.1:9090/alerts) | Rule evaluation and pending or firing alerts |
| [Alertmanager](http://127.0.0.1:9093/) | Notification groups and active alerts |

Run `docker compose logs -f alert-receiver` for JSON notifications. No
external email or Wazuh connection is required. Stop with `docker compose down`.
Named volumes retain readings and monitoring state. Prometheus retains up to
48 hours of history with a 512 MB retention setting for blocks. The active
head and write-ahead log require additional disk space.

See the [monitoring guide](monitoring/README.md) for rate settings, PromQL,
the fixed dataset and a reproducible incorrect-average alert.

## Tests

Run the Python tests in the existing image without network access beyond loopback.

```sh
docker run --rm --network none \
  -v "$PWD/tests:/check/tests:ro" -v "$PWD/apps:/check/apps:ro" \
  -v "$PWD/monitoring:/check/monitoring:ro" -w /check \
  temperature-attack-tolerance-baseline:local python -m unittest discover -s tests -v
docker compose run --rm --no-deps -v "$PWD/tests/alerts.test.yml:/tests/alerts.test.yml:ro" \
  --entrypoint /bin/promtool prometheus test rules /tests/alerts.test.yml
```

## Planned experiments

- **Moving Target Defense.** Rotate traffic between Flask, FastAPI and Go
  implementations behind a stable endpoint. Measure response correctness,
  failed requests, throughput and p95 latency during handovers.
- **Software supply chain security.** Verify image signatures with Cosign
  before deployment and run the verified digest. Keep a working instance
  available when a candidate fails verification. Measure verification time,
  rejected updates and service continuity.

Both mechanisms are planned. The baseline currently runs Flask only.

## AI usage

Codex assisted with adapting the Project 1 services to Compose, recovering the
Incus laboratory, connecting the Project 2 services to K3s and Prometheus,
implementing tests, checking the local deployments and preparing documentation.
