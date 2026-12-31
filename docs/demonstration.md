# Demonstration guide

The two demonstrations use different environments. The saved
[measurements](../evaluation/README.md) can be inspected without running either.

## 1. A query during a route change

**Environment.** Start the three [Compose variants](../infra/compose/README.md#three-implementations)
in round-robin mode. In one terminal, follow the proxy log.

```bash
docker compose -f compose.yaml -f infra/compose/variants.yaml logs -f --tail=10 proxy
```

From another terminal, read the mean and look for the response ID in the log.

```bash
curl -i http://127.0.0.1:5003/average
```

Repeat after a scheduled switch. The URL stays the same. The
`X-MTD-Backend` header names the responding implementation. A `route_change`
event with `reason=timer` explains a scheduled switch. A `retry` event
identifies a second attempt for the same request ID.

**What to look for.** A stalled connection can outlast the client's deadline
even after the proxy starts forwarding *new* requests elsewhere. The proxy
allows 1.2 s per attempt and 2.5 s total. In an automatic mode it can retry
one read on another eligible variant. Compare the [recorded fault trials](../evaluation/failover.md)
with the [scheduled switches](../evaluation/scaling-random.md#scheduled-rotations).
The forced failures occurred without timed rotations.

Stop Compose with the same pair of files as at startup.

```bash
docker compose -f compose.yaml -f infra/compose/variants.yaml down
```

## 2. A signed image with an incorrect result

**Environment.** Use the [configured Incus lab](../infra/incus/README.md).
The [recorded admission decisions](../evaluation/publication.md) are available
without access to the private registry or signing host.

```bash
./monitoring/grafana/start
./supply-chain/release check
```

1. Open [Grafana](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light).
   In **Requests**, select a row marked **Pass**. Compare the client reference
   with the observed mean and identify the pod and digest.
2. Open **Supply chain**. Allow one 15 s scrape interval. Compare the deployed
   images with the four isolated checks. A rejected candidate earns **Passed**
   only when the observed reason matches the expected one.
3. The first three cases fail admission. The last image has an authorized
   signature. Its isolated pod returns 95 °C where the reference is 25.42 °C
   on the recorded dataset. The release check rejects that value. The test
   pod has no Service and receives no client traffic.
4. In Wazuh, filter by `rule.groups:security_tests`. Compare those events
   with the [recorded failover and readmission](../evaluation/monitoring.md)
   under `incidents` and `operations`.

The check uses prebuilt fixtures and records fresh verification results.
It does not sign a release or change the serving route. The release command
also checks the running images before executing the isolated cases.

## Limits

Checking two means cannot establish correctness for all inputs. A corrupt
Storage aggregate can mislead both the application and its reference check.
The host, the proxy and Storage remain shared dependencies.
