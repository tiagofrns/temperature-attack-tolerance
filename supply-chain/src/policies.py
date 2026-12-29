"""Apply trust policy before admitting any workload. Never label the P1 namespace."""
import base64
import secrets
import subprocess
from lab import REGISTRY, LOCAL, apply, node, kube


def install():
    # Per-registry trust, hot-loaded by containerd, no kubelet restart.
    node("k3s-node1", "sh", "-ec", """
        dir=/var/lib/rancher/k3s/agent/etc/containerd/certs.d/10.171.72.91:5050
        mkdir -p "$dir"
        cat > "$dir/registry.crt"
        cat > "$dir/hosts.toml" <<'TOML'
server = "https://10.171.72.91:5050"
[host."https://10.171.72.91:5050"]
  capabilities = ["pull", "resolve"]
  ca = "registry.crt"
TOML
        """, data=(LOCAL/"registry.crt").read_text())
    reader = node("oci-registry", "cat", "/etc/ssle/reader.json")
    for group, repos, role in (("analytics", ("flask", "go", "rust"), "analytics"),
                               ("proxy", ("proxy",), "infrastructure")):
        ns = "ssle-" + group
        apply({"apiVersion":"v1", "kind":"Namespace",
               "metadata":{"name":ns, "labels":{"policy.sigstore.dev/include":"true"}}})
        apply({"apiVersion":"v1","kind":"Secret","type":"kubernetes.io/dockerconfigjson",
               "metadata":{"name":"registry-reader","namespace":ns},
               "data":{".dockerconfigjson":base64.b64encode(reader.encode()).decode()}})
        if group == "proxy" and not kube("-n", ns, "get", "secret", "mtd-dashboard", "--ignore-not-found", "-o", "name"):
            apply({"apiVersion":"v1","kind":"Secret","metadata":{"name":"mtd-dashboard","namespace":ns},
                   "data":{"token":base64.b64encode(secrets.token_hex(32).encode()).decode()}})
        allowed = [REGISTRY + "/ssle/" + name for name in repos]
        apply({"apiVersion":"policy.sigstore.dev/v1beta1","kind":"ClusterImagePolicy",
               "metadata":{"name":ns+"-signers"},
               "spec":{"images":[{"glob":repo+"@sha256:*"} for repo in allowed],
                       "authorities":[{"name":role,"key":{"data":(LOCAL/(role+".pub")).read_text()}}]}})
        # Enforce role-to-repository binding independently of the signature.
        regex = REGISTRY.replace(".", "[.]") + "/ssle/("+"|".join(repos)+")@sha256:[a-f0-9]{64}"
        selector = {"matchLabels":{"kubernetes.io/metadata.name":ns}}
        conditions = [f"object.spec.{field}.all(c, c.image.matches('^{regex}$'))"
                      for field in ("containers","initContainers","ephemeralContainers")]
        policy = "ssle-allowed-"+group
        apply({"apiVersion":"admissionregistration.k8s.io/v1","kind":"ValidatingAdmissionPolicy",
               "metadata":{"name":policy},
               "spec":{"failurePolicy":"Fail","matchConstraints":{"namespaceSelector":selector,
                       "resourceRules":[{"apiGroups":[""],"apiVersions":["v1"],"operations":["CREATE","UPDATE"],
                                         "resources":["pods","pods/ephemeralcontainers"]}]},
                       "validations":[{"expression":conditions[0]+" && (!has(object.spec.initContainers) || "+
                         conditions[1]+") && (!has(object.spec.ephemeralContainers) || "+conditions[2]+")",
                         "message":"Expected an approved "+group+" repository and immutable digest"}]}})
        apply({"apiVersion":"admissionregistration.k8s.io/v1","kind":"ValidatingAdmissionPolicyBinding",
               "metadata":{"name":policy},"spec":{"policyName":policy,"validationActions":["Deny"],
                                                  "matchResources":{"namespaceSelector":selector}}})
        print(ns,role,"configured")


if __name__ == "__main__":
    try:
        install()
    except subprocess.CalledProcessError as e:
        raise SystemExit(e.stderr[:900])
