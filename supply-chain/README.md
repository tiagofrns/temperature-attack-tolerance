# Signed releases on K3s

The [Incus lab](../infra/incus/README.md) runs its own registry and Sigstore
Policy Controller. Each release has two independent checks. K3s verifies
who signed the image. The release script compares the result from the
candidate pod with the mean calculated from Storage.

## Inspect the current deployment

Run from the repository root with the lab online.

| Command | Effect |
| --- | --- |
| `./supply-chain/release verify` | Check live signatures, images, routes and means. Refresh **Deployed images**. |
| `./supply-chain/release check` | Also exercise the four isolated candidates and refresh **Security tests**. |
| `./supply-chain/release go` | Build and stage the Go implementation. Other components are `flask`, `rust` and `proxy`. |

The first two commands use the configured references. Only the last one
requests a new release. For a changed image, review the component, signing
role and digest prefix before answering `y`. Enter cancels. Approval binds
the signature to the full digest. An unchanged image is verified again
without a new signature.

## What the four checks establish

| Candidate | Expected decision | Stage |
| --- | --- | --- |
| `go-unsigned` | Missing signature | Server-side dry run |
| `go-untrusted` | Untrusted signer | Server-side dry run |
| `proxy-cross` | Wrong authority for the proxy | Server-side dry run |
| `go-wrong` | Incorrect mean despite a valid signature | Isolated pod, no Service |

In [Grafana](../monitoring/README.md#grafana), **Rejected** describes the
candidate. **Passed** means the test observed the expected rejection reason.
The last case uses the same comparison as a real release. On the recorded
dataset it returned 95 °C instead of 25.42 °C. It never received client
traffic. See [measurements and limitations](../evaluation/publication.md).

## Publication and recovery

1. The [build process](src/build) pushes an OCI image to the private
   registry. The [signing server](src/sign) signs the approved digest with
   Cosign and shuts down. The build host has no signing key.
2. [Admission policies](src/policies.py) restrict repositories and require
   digest references in `analytics` and `proxy`. Analytics and proxy images
   require different signing authorities. The original `core` namespace is
   outside these policies. The API server rejects new protected workloads
   when the required verifier is unavailable.
3. The [release script](src/deploy.py) checks the selected pod's image ID
   and queries it directly. Two consecutive uncached results must match
   stable reference data within six attempts. A mismatch stops the release.
4. For a new Analytics release, the script creates a versioned Service and
   stages a proxy with the new route. It switches the selector of `proxy/mtd`
   only after checking the candidate proxy. If the expected endpoint does
   not appear within 20 polls, it restores the prior selector. On success
   it waits 4 s before scaling the old proxy to zero.

The current script stages one pod per release. Its live check expects
one non-terminating pod. The [scaling runs](../evaluation/scaling.md)
used separate workloads and did not verify multi-replica publication.

The operator and host administrator are trusted. Both signing keys reside
on the same signing server. Verification uses local public keys without a
public transparency log. A valid signature does not establish correctness
on untested inputs or cover the route configuration.

## Audit records

The [audit writer](src/audit.py) retains full references in the local
`.local/decisions.jsonl` journal. Pushgateway publishes the most recent
result per component. [Wazuh](../monitoring/README.md#wazuh-alerts) keeps
tests, incidents and operational events separate. A failed candidate leaves
the status of the serving image visible.

<details>
<summary>Provisioning on the existing K3s base</summary>

This sequence assumes the original worker artifacts, Debian 13 image with
package indexes, Incus, Docker, Python with pip, Go, and Rust with the x86-64
musl target. Verify that addresses 10.171.72.91 through 10.171.72.94 are
available. It configures lab resources and can restart Wazuh services.
Start at the repository root and review each image before approving it.

```bash
set -e
cd supply-chain
./setup/tools
./setup/instances
python3 setup/packages.py
../infra/incus/bin/incus exec oci-registry -- bash -s < setup/registry.sh
./setup/prepare
./setup/security-node
./setup/controller
python3 src/policies.py
./setup/alerts
./src/build flask go rust proxy go-unsigned go-untrusted proxy-cross go-wrong
for image in flask go rust proxy go-untrusted proxy-cross go-wrong; do
    ./src/sign "$image"
done
PYTHONPATH=src python3 -B -c 'from deploy import stage, NAMES
for name in NAMES:
    stage(name)'
./release check
```

The registry configuration, signing references and locally installed tools
under `.local/` are specific to the host. Signing material stays outside Git.

</details>
