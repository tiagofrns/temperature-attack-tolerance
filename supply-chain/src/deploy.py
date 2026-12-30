"""Validate release candidates on internal addresses before moving the service."""
import hashlib
import json
import subprocess as sp
import time
import sys
from audit import record
from lab import NAMES, TESTS, apply, kube, namespace, ref


def version(label):
    return label + "-" + ref(label).split(":")[-1][:12]


def service(name, ns, target, external=False):
    spec = {"selector":{"release":target},"ports":[{"name":"http","port":5003,"targetPort":"http"}]}
    if external:
        spec["type"] = "NodePort"
        spec["ports"][0]["nodePort"] = 30503
    return dict(apiVersion="v1", kind="Service", metadata=dict(name=name, namespace=ns), spec=spec)


def selection():
    name = kube("-n", "proxy", "get", "service", "mtd", "--ignore-not-found",
                "-o", "jsonpath={.spec.selector.release}")
    if not name:
        return "random"
    container = json.loads(kube("-n", "proxy", "get", "deploy", name, "-o", "json"))["spec"]["template"]["spec"]["containers"][0]
    env = {e["name"]: e.get("value") for e in container["env"]}
    return env.get("ANALYTICS_BACKEND") or env["MTD_MODE"]


def deployment(label, mode="random"):
    component = label.split("-")[0]
    name = version(label)
    env = {"STORAGE_URL":"http://storage.core.svc.cluster.local:5002", "GOMAXPROCS":"2"}
    if component == "proxy":
        if mode not in ("random", "round-robin", *NAMES[:-1]):
            raise ValueError("Invalid MTD mode")
        env["MTD_MODE"] = "static" if mode in NAMES[:-1] else mode
        env["CLIENT_VALIDATION_URL"] = "http://client-validation.core.svc.cluster.local:8003"
        if env["MTD_MODE"] == "static":
            env["ANALYTICS_BACKEND"] = mode
        # A proxy revision binds three immutable Services and their signed manifests.
        for variant in NAMES[:-1]:
            prefix = variant.upper()
            env[prefix+"_URL"] = f"http://{version(variant)}.analytics.svc.cluster.local:5003"
            env[prefix+"_IMAGE"], env[prefix+"_IMAGE_ID"] = ref(variant).split("@")
        name += "-" + hashlib.sha256(json.dumps(env,sort_keys=True).encode()).hexdigest()[:10]
    labels = {"release":name, "app":component}
    container = dict(name=component, image=ref(label), imagePullPolicy="IfNotPresent",
                     ports=[dict(name="http",containerPort=5003)],
                     env=[dict(name=k,value=v) for k,v in env.items()],
                     securityContext=dict(allowPrivilegeEscalation=False, readOnlyRootFilesystem=True,
                                          capabilities={"drop":["ALL"]}),
                     resources={"limits":{"memory":"128Mi","cpu":"500m"},
                                "requests":{"memory":"24Mi","cpu":"10m"}},
                     readinessProbe={"httpGet":{"path":"/healthz","port":5003},"periodSeconds":3})
    pod = dict(containers=[container], automountServiceAccountToken=False,
               nodeSelector={"kubernetes.io/hostname":"k3s-node1"},
               securityContext=dict(runAsNonRoot=True,runAsUser=10001,runAsGroup=10001),
               imagePullSecrets=[dict(name="registry-reader")])
    if component == "proxy":
        container["env"].append(dict(name="MTD_DASHBOARD_TOKEN",
                                     valueFrom={"secretKeyRef":{"name":"mtd-dashboard","key":"token"}}))
        container["livenessProbe"] = {"httpGet":{"path":"/livez","port":5003},"periodSeconds":10}
    else:
        for key, field in (("POD_NAME", "metadata.name"), ("POD_UID", "metadata.uid")):
            container["env"].append(dict(name=key, valueFrom={"fieldRef":{"fieldPath":field}}))
        pod["volumes"] = [dict(name="protection",hostPath=dict(path="/var/lib/analytics-protection/analytics",type="Directory"))]
        container["volumeMounts"] = [dict(name="protection",mountPath="/run/analytics-protection",readOnly=True)]
    return dict(apiVersion="apps/v1",kind="Deployment",metadata=dict(name=name,namespace=namespace(component)),
                spec=dict(replicas=1,selector={"matchLabels":labels},minReadySeconds=3,
                          template=dict(metadata={"labels":labels},spec=pod)))


def admission(obj):
    # A dry run alone could succeed if this namespace were no longer protected.
    ns = obj["metadata"]["namespace"]
    labels = json.loads(kube("get", "namespace", ns, "-o", "json"))["metadata"]["labels"]
    policy = kube("get", "validatingwebhookconfiguration", "policy.sigstore.dev",
                  "-o", "jsonpath={.webhooks[0].failurePolicy}")
    if labels.get("policy.sigstore.dev/include") != "true" or policy != "Fail":
        raise RuntimeError("Sigstore admission policy unavailable in " + ns)
    # Exercise CREATE admission even when the running deployment is unchanged.
    probe = dict(obj, metadata=dict(obj["metadata"], name="check-"+obj["metadata"]["name"]))
    try:
        apply(probe, dry=True)
    except sp.CalledProcessError as err:
        msg = err.stderr.lower()
        if "policy.sigstore.dev" not in msg or "denied the request" not in msg:
            raise
        if "no signatures found" in msg:
            return "Missing signature"
        if "no matching signatures" in msg or "invalid signature" in msg:
            return "Untrusted signer"
        raise
    return None


def read(ns, kind, name, port, path):
    return json.loads(kube("get", "--request-timeout=6s", "--raw",
                           f"/api/v1/namespaces/{ns}/{kind}/{name}:{port}/proxy/{path}",timeout=10))


def correct(ns, pod, fixture=False):
    passes = 0
    for _ in range(6):
        before = read("core","services","storage",5002,"stats")
        result = read(ns,"pods",pod,5003,"average")
        after = read("core","services","storage",5002,"stats")
        if before != after or not before["measurements"] or result.get("cached") is not False:
            passes = 0
            time.sleep(1)
            continue
        expected = round(before["sum_temperature"] / before["measurements"],2)
        observed = result["average_temperature"]
        if observed != expected:
            print("Storage",expected,"°C, candidate", observed,"°C")
            if fixture and observed != 95:
                raise RuntimeError("Unexpected value from the 95 °C fixture")
            return False
        passes += 1
        if passes == 2:
            return True
    raise RuntimeError("Inconclusive storage readings, promotion cancelled")


def running(label, ns, name):
    kube("-n", ns, "rollout", "status", "deployment/"+name, "--timeout=100s", timeout=115)
    pods = json.loads(kube("-n", ns, "get", "pods", "-l", "release="+name, "-o", "json"))["items"]
    pod, = [p for p in pods if not p["metadata"].get("deletionTimestamp")]
    if (pod["spec"]["containers"][0]["image"] != ref(label)
            or pod["status"]["containerStatuses"][0]["imageID"] != ref(label)):
        raise RuntimeError("Unexpected candidate")
    return pod["metadata"]["name"]


def verify(label, mode):
    obj = deployment(label, mode)
    ns, name = obj["metadata"]["namespace"], obj["metadata"]["name"]
    reason = admission(obj)
    if reason:
        return "Rejected", reason
    svc = "mtd" if label == "proxy" else name
    spec = json.loads(kube("-n", ns, "get", "svc", svc, "-o", "json"))["spec"]
    if spec["selector"] != {"release":name} or (label == "proxy" and spec["ports"][0].get("nodePort") != 30503):
        return "Failed", "Unexpected service"
    pod = running(label, ns, name)
    if label == "proxy":
        live = json.loads(kube("-n", ns, "get", "pod", pod, "-o", "json"))["spec"]["containers"][0]
        expected = obj["spec"]["template"]["spec"]["containers"][0]
        if {v["name"]:v for v in live["env"]} != {v["name"]:v for v in expected["env"]}:
            return "Failed", "Unexpected routes"
    if not correct(ns, pod):
        return "Failed", "Wrong mean"
    return "Running", "Signature and mean"


def check_live():
    failed = []
    for label in NAMES:
        try:
            decision, reason = verify(label, selection() if label == "proxy" else "random")
        except (sp.SubprocessError, KeyError, ValueError, RuntimeError) as err:
            print(getattr(err, "stderr", None) or str(err), file=sys.stderr)
            decision, reason = "Unknown", "Check incomplete"
        ok = decision == "Running"
        record(label, decision, reason, kind="deployment", result="Passed" if ok else "Failed")
        if not ok:
            failed.append(label)
    if failed:
        raise RuntimeError("Falhou a verificação de " + ", ".join(failed))


def negative_test(label):
    obj = deployment(label)
    denial = admission(obj)
    if denial:
        if label == "proxy-cross" and denial == "Untrusted signer":
            denial = "Wrong authority"
        expected = {"go-unsigned":"Missing signature", "go-untrusted":"Untrusted signer",
                    "proxy-cross":"Wrong authority"}
        return "Rejected", denial, expected.get(label) == denial
    if label != "go-wrong":
        return "Admitted", "Unexpected admission", False
    # This fixture has no Service and is never added to the proxy.
    ns, name = obj["metadata"]["namespace"], obj["metadata"]["name"]
    obj["spec"].pop("replicas")
    apply(obj)
    try:
        kube("-n", ns, "scale", "deployment/"+name, "--replicas=1")
        if correct(ns, running(label, ns, name), fixture=True):
            return "Accepted", "Unexpected mean", False
        return "Rejected", "Wrong mean", True
    finally:
        kube("-n", ns, "scale", "deployment/"+name, "--replicas=0")


def check_tests():
    failed = []
    for label in TESTS:
        try:
            decision, reason, ok = negative_test(label)
        except (sp.SubprocessError, KeyError, ValueError, RuntimeError) as err:
            print(getattr(err, "stderr", None) or str(err), file=sys.stderr)
            decision, reason, ok = "Unknown", "Check incomplete", False
        record(label, decision, reason, kind="test", result="Passed" if ok else "Failed")
        if not ok:
            failed.append(label)
    if failed:
        raise RuntimeError("Testes sem sucesso: " + ", ".join(failed))


def switch(name, pod):
    """Keep the original client DNS name and move its NodePort to the protected Service."""
    ns = "proxy"
    existing = kube("-n", ns, "get", "svc", "mtd", "--ignore-not-found", "-o", "json")
    previous = json.loads(existing)["spec"] if existing else None
    old = previous["selector"]["release"] if previous else None
    entry = json.loads(kube("-n", "core", "get", "svc", "analytics", "-o", "json"))["spec"]
    dns = "mtd.proxy.svc.cluster.local"
    migrate = entry["type"] != "ExternalName"
    if migrate:
        if entry["selector"].get("app") not in ("analytics", "mtd-proxy") or entry["ports"][0].get("nodePort") != 30503:
            raise RuntimeError("Unexpected legacy service, refusing to change it")
    elif entry.get("externalName") != dns:
        raise RuntimeError("Unexpected analytics alias")

    def patch_entry(spec):
        kube("-n", "core", "patch", "svc", "analytics", "--type=merge", "-p", json.dumps({"spec":spec}))

    if migrate:
        patch_entry({"type":"ExternalName", "externalName":dns, "selector":None,
                     "ports":[{"name":"http", "port":5003, "targetPort":"http"}]})
    try:
        apply(service("mtd", ns, name, True))
        for _ in range(20):
            time.sleep(1)
            state = json.loads(kube("-n", ns, "get", "endpointslices", "-l", "kubernetes.io/service-name=mtd", "-o", "json"))
            ready = [e["targetRef"]["name"] for s in state["items"] for e in s.get("endpoints", []) if e["conditions"]["ready"]]
            if ready == [pod]:
                break
        else:
            raise RuntimeError("Endpoint did not converge")
        if migrate:
            # Allow CoreDNS caches to expire before retiring the legacy workloads.
            kube("-n", "core", "exec", "deploy/temperature-client", "--", "python3", "-c", """
import socket, time, urllib.request
for _ in range(30):
    try:
        if socket.gethostbyname("analytics") == socket.gethostbyname("mtd.proxy.svc.cluster.local"):
            with urllib.request.urlopen("http://analytics:5003/healthz", timeout=3) as r:
                if r.headers.get("X-MTD-Backend") in ("go","rust","flask"):
                    break
    except OSError:
        pass
    time.sleep(1)
else:
    raise SystemExit("Protected client route unavailable")
""", timeout=50)
    except (Exception, KeyboardInterrupt):
        if previous:
            restore = service("mtd", ns, old, True)
            restore["spec"]["ports"][0]["nodePort"] = previous["ports"][0]["nodePort"]
            apply(restore)
        elif migrate:
            kube("-n", ns, "patch", "svc", "mtd", "--type=merge", "-p", '{"spec":{"type":"ClusterIP"}}')
        if migrate:
            patch_entry(dict(entry, externalName=None))
        raise
    if old and old != name:
        time.sleep(4)
        kube("-n", ns, "scale", "deployment/"+old, "--replicas=0")
    if migrate:
        for workload in ("mtd-proxy", "analytics", "analytics-go", "analytics-rust"):
            if kube("-n","core","get","deploy",workload,"--ignore-not-found","-o","name"):
                kube("-n","core","scale","deployment/"+workload,"--replicas=0")


def stage(label, mode=None):
    if label not in NAMES:
        raise ValueError("A test image cannot be promoted")
    obj = deployment(label, mode or (selection() if label == "proxy" else "random"))
    ns, name = obj["metadata"]["namespace"], obj["metadata"]["name"]
    reason = admission(obj)
    if reason:
        record(label, "Rejected", reason)
        raise RuntimeError(reason)
    # Replicas of a previous revision may have been set to zero.
    obj["spec"].pop("replicas")
    apply(obj)
    kube("-n", ns, "scale", "deployment/"+name, "--replicas=1")
    try:
        pod = running(label, ns, name)
        if not correct(ns, pod):
            record(label, "Rejected", "Wrong mean")
            raise RuntimeError("Incorrect result, original service retained")
        if label == "proxy":
            switch(name, pod)
        else:
            apply(service(name, ns, name))
    except (Exception, KeyboardInterrupt):
        svc = "mtd" if label == "proxy" else name
        active = kube("-n", ns, "get", "service", svc, "--ignore-not-found", "-o", "jsonpath={.spec.selector.release}")
        if active != name:
            kube("-n", ns, "scale", "deployment/"+name, "--replicas=0")
        raise
