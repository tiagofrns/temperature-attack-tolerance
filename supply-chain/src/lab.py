"""Operations restricted to the Project 2 Incus project and registry."""
import json
import re
import subprocess as sp
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOCAL = HERE / ".local"
INCUS = str(HERE.parent / "infra/incus/bin/incus")
REGISTRY = "10.171.72.91:5050"
NAMES = ("flask", "go", "rust", "proxy")
TESTS = ("go-unsigned", "go-untrusted", "proxy-cross", "go-wrong")


def run(*args, data=None, timeout=90):
    return sp.run(args, input=data if data is not None else "", capture_output=True, text=True, timeout=timeout, check=True).stdout.strip()


def node(host, *args, **kwargs):
    return run(INCUS, "exec", host, "--", *args, **kwargs)


def kube(*args, **kwargs):
    return node("k3s-master", "k3s", "kubectl", *args, **kwargs)


def apply(obj, dry=False):
    return kube("apply", "--server-side", *(["--dry-run=server"] if dry else []),
                "-f", "-", data=json.dumps(obj))


def ref(label):
    if label not in NAMES + TESTS:
        raise ValueError(label)
    name = label.split("-")[0]
    value = (LOCAL / (label + ".ref")).read_text().strip()
    if not re.fullmatch(re.escape(REGISTRY + "/ssle/" + name) + r"@sha256:[0-9a-f]{64}", value):
        raise ValueError("Invalid manifest reference")
    return value


def namespace(name):
    return "ssle-proxy" if name == "proxy" else "ssle-analytics"
