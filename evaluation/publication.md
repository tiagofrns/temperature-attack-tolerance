# Signed publication and recovery

[Release procedure](../supply-chain/README.md) · [Publication](publication.csv) · [Admission probes](sigstore.csv) · [Combined failure](combined.csv)

On 29 December 2026 we measured the time required to admit and activate
a signed proxy revision in K3s. We then rolled back to the original digest
and measured what happened when the verifier was unavailable.

## Rejection cases

| Candidate | Admission | Functional check | Client traffic |
| --- | --- | --- | --- |
| Unsigned Go image | Missing signature | Not run | None |
| Go signed by a test key | Untrusted signer | Not run | None |
| Proxy signed by the Analytics key | Wrong authority | Not run | None |
| Go returning 95 °C | Accepted | Wrong mean, expected 25.42 °C | None |

The first three decisions came from server-side dry runs against the live
admission policy. The fourth ran in a pod with no Service. The function
used by the release script detected the incorrect result. We did not attempt
a live traffic switch to that fixture.

![Four isolated checks in Grafana. Rejected is the expected decision in all four cases.](figures/release-checks.png)

## Publication and rollback

The proxy ran in random mode behind NodePort 30503. We deployed
`fe84c6be5b10` and rolled back to `12bb7224e07e`. These are abbreviated
SHA-256 digests. Both operations used the normal five requests/s per-IP
limit and existing lab traffic.

| Measurement | Update | Rollback |
| --- | ---: | ---: |
| Mutating webhook | 3.597 ms | 2.895 ms |
| Validating webhook | 8.716 ms | 7.050 ms |
| Both webhooks | 12.314 ms | 9.945 ms |
| Complete server-side dry run | 15.181 ms | 12.412 ms |
| Deployment apply | 12.547 ms | 21.117 ms |
| Start of staging to first correct response from target | 8.596 s | 9.543 s |
| Selector update to first correct response from target | 630 ms | 569 ms |
| Start of staging to retirement of previous revision | 13.583 s | 14.626 s |
| Correct client reads during operation | 13/13 | 15/15 |

The dry run includes both webhooks. Applying the Deployment is a separate
API call. Staging includes readiness and functional checks, switching the
Service and a four-second wait before retiring the previous proxy.
Durations are rounded separately.

The generator sent one read per second. It received 54 correct responses,
including 26 outside the two operations. Across all traffic the proxies
logged 109 HTTP 200s and one HTTP 429. The rejection came from other
traffic between the operations. In a separate preliminary attempt at two
reads per second one of nine reads returned HTTP 429 before any switch.

## Verifier outage

After rollback, we made the Sigstore webhook unavailable. We submitted a
zero-replica Deployment with a signed image to exercise admission without
starting a new application pod. All 46 blocked requests failed at the
mutating webhook because the Service had no available endpoints. Signature
verification could not begin.

We requested restoration after 12 s. The first accepted probe completed
21.821 s after that request. During the 33.821 s interval the running
proxy served 34 correct client reads. The [probe timestamps](sigstore.csv)
are relative to the restoration request. Across the complete observation
period the generator received 46 correct replies and the proxy logged
86 HTTP 200s, including background traffic.

## Concurrent failures

We removed the only active Flask pod while Sigstore was unavailable.
Both runs used one read per second. Times below start at the deletion request.

| Observation | 30 s grace period | 1 s grace period |
| --- | ---: | ---: |
| Destination and reason | Go, timer | Rust, failover |
| Route changed | 15.919 s | 2.189 s |
| First correct reply from alternative | 16.074 s | 3.109 s |
| Gap between replies across switch | 0.997 s | 0.997 s |
| Blocked replacement pod creations | 13 | 12 |
| First successful admission probe | 32.320 s | 33.194 s |
| Replacement first observed | 33.695 s | 33.096 s |
| Replacement Ready | 37.549 s | 36.997 s |
| Flask eligible at proxy | 40.737 s | 40.216 s |
| Correct generator reads | 53/53 | 53/53 |

With the normal grace period, Flask continued serving until the timer
selected Go. Only the short grace period caused reactive failover. Rust
had already passed admission and could serve while the verifier was offline.

The replacement controller and admission probes ran independently. In the
second run we observed the pod just before the next successful probe.
The probe bounds recovery time at its sampling resolution. Flask eligibility
means the proxy can select it on a later change.

Each grace period was measured once. Sampling once per second cannot rule
out shorter outages. These results concern one backend and an unavailable
verifier on a shared host. They do not cover loss of the host or Storage.
