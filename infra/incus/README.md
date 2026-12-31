# Running the configured Incus lab

These commands target the existing Ubuntu host and its Incus instances.
A fresh clone has no K3s volumes, registry contents, keys or site-specific
configuration. Use [Docker Compose](../compose/README.md) to run locally
without those resources. Run all commands below from the repository root.

## Start and inspect

```bash
./infra/incus/bin/incus list
./lab status
```

The wrapper locates the Incus project containing `k3s-master`. Set
`LAB_INCUS_PROJECT` if the host contains more than one matching project.
Check free disk space and memory first. The launcher checks each stopped
instance before starting it and leaves running instances in place if a
later check fails. The Wazuh container has 3 GiB of RAM and a 768 MiB
indexer heap.

```bash
./lab app
./lab monitor
./lab wazuh
./monitoring/grafana/start
```

The app group starts `oci-registry`, `k3s-master`, `k3s-security` and
`k3s-node1`, waits for the cluster and verifies the configured releases.
The original DNS and mail services have separate `./lab dns` and
`./lab mail` commands. Use them if the corresponding legacy agents and
targets are required.

For direct control without the launcher, start only stopped instances with
`./infra/incus/bin/incus start NAME`. Start the registry and control plane
before the two workers. Check the resulting deployments and endpoints.

```bash
./infra/incus/bin/incus exec k3s-master -- k3s kubectl get nodes
./infra/incus/bin/incus exec k3s-master -- k3s kubectl get pods,svc -A | grep -E '^(core|analytics|proxy|cosign-system) '
./infra/incus/verify
```

The last command checks application sources, service routing, live image
references, Prometheus and Wazuh. It needs the complete monitoring stack.
It records fresh verification results. It does not publish an image.

## Trace a request

```bash
curl -i --noproxy '*' http://10.171.72.74:30503/average
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n proxy logs -l app=proxy --tail=5
```

The lab sensor was scaled to zero to preserve the three SQLite readings
used for evaluation. That dataset gave a mean of 25.42 °C. Compose uses
a different volume and a live sensor.

For a client verdict, select a recent **Pass** row in [Grafana](http://127.0.0.1:3000/d/mtd/mtd-request-flow?kiosk&theme=light).
Copy the full request ID and look it up before the logs rotate.

```bash
read -r -p "X-Request-ID: " id
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n proxy logs -l app=proxy --tail=-1 --since=15m | grep -F -- "$id"
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n core logs deploy/storage --since=15m | grep -F -- "$id"
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n core logs deploy/temperature-client --since=15m | grep -F -- "$id"
```

| Evidence | Fields |
| --- | --- |
| Final response | `backend`, `status`, `duration_ms` |
| Route and version | `target`, `backend_image`, `backend_image_id` |
| Replying instance | `analytics_pod`, `analytics_pod_uid` |
| Fresh read | `storage_pod` and a matching `stats` log entry in Storage |
| Monitoring client | `client_validation` with `expected`, `observed` and `outcome` |

To inspect the current pod identities for a versioned Service, use its
name from the proxy route.

```bash
read -r -p "Analytics Service name: " service
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n analytics get endpointslices -l "kubernetes.io/service-name=$service" -o wide
./infra/incus/bin/incus exec k3s-master -- k3s kubectl -n analytics get pods -o wide
```

## Select a routing mode

| Command | Result |
| --- | --- |
| `./infra/incus/proxy random` | Switch to a different healthy implementation every 20 to 40 s |
| `./infra/incus/proxy round-robin` | Cycle through the healthy implementations every 30 s |
| `./infra/incus/proxy static` | Keep Flask fixed |
| `./infra/incus/proxy go` or `./infra/incus/proxy rust` | Pin a specific signed variant |

Changing mode stages a proxy revision before switching `proxy/mtd`.
The previous revision scales to zero after a successful handover.
Timed changes within a mode run in memory. All modes use NodePort 30503.

## Maintenance

- [Signed releases](../../supply-chain/README.md) cover the variants and proxy.
  `./supply-chain/release verify` checks current versions. `./supply-chain/release check`
  also exercises the four isolated candidates.
- `./infra/incus/update-client build` builds the local monitoring client and
  prints its image ID. After review, pass the full `sha256:…` ID to
  `./infra/incus/update-client` to update the client, internal validation
  Service and alert rules.
- `./infra/incus/storage build` prints the local Storage image ID.
  `./infra/incus/storage deploy sha256:…` imports the reviewed image and
  reuses the SQLite claim on the same node. The script restores the
  Recreate strategy after the handover.
- `./infra/incus/bin/resources` updates the resource exporter. Its access
  to `metrics.k8s.io` in `analytics` and `proxy` is limited to listing pod metrics.
- [Prometheus](http://10.171.72.21:9090/targets) scrapes every 15 s.
  Alertmanager runs inside the monitoring container. [Wazuh](https://10.171.72.186/)
  uses a local certificate. Check agent assignments after re-enrollment.

## Shutdown

Stop Grafana separately with `docker compose -f monitoring/grafana/compose.yaml stop`.
For an application-only shutdown, stop the worker, security node, control plane
and registry in that order. The volumes remain on disk.

```bash
./infra/incus/bin/incus stop k3s-node1 --timeout 150
./infra/incus/bin/incus stop k3s-security --timeout 150
./infra/incus/bin/incus stop k3s-master --timeout 150
./infra/incus/bin/incus stop oci-registry --timeout 150
```

`./lab stop` also stops the other configured Incus services, including
monitoring, DNS and mail.
