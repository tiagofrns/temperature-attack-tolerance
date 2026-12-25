# SSLE Project 2 | Attack Tolerance in Temperature Monitoring

This project explores how a temperature monitoring service can keep serving
correct readings while switching between implementations and rejecting
untrusted container updates. This is the second project for Large-Scale
Systems Security (SSLE).

## Current baseline

The Flask Analytics service, sensor and SQLite storage come from
[Project 1](https://github.com/tiagofrns/containerized-threat-monitoring).
Ingestion now uses Docker Compose service discovery. The four processes share
a single local image to keep disk usage low.

```text
Sensor -> Ingestion -> Storage (SQLite) <- Analytics <- Client
                              /stats       /average
                                           /metrics
```

## Run locally

With Docker Compose installed, run the following commands from the repository root.

```sh
docker compose build storage
docker compose up -d
docker compose ps
curl -fsS http://127.0.0.1:5003/average
curl -fsS http://127.0.0.1:5003/metrics
```

Allow the sensor to send its first reading. Before that, the average is
`null`. The sensor sends a sample every five seconds. Only Analytics publishes a
host port, bound to loopback. Run `docker compose down` to stop the services.
The named volume retains the readings between runs.

## Test the baseline

The HTTP integration test uses a temporary database and three fixed readings
(20, 24 and 28 °C). It checks that all three writes reach Storage, the mean is
24 °C and Analytics exposes request metrics.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r apps/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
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

Codex assisted with adapting the Project 1 services to Compose, writing the
integration test and preparing this README.
