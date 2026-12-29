"""Assemble a deterministic OCI layer in build-server, publish via Skopeo."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def put(kind, data):
    sha = digest(data)
    (blobs / sha[7:]).write_bytes(data)
    return dict(mediaType="application/vnd.oci.image." + kind, digest=sha, size=len(data))


def read(descriptor):
    return json.loads((blobs / descriptor["digest"][7:]).read_bytes())


def add(name, contents, mode=0o644):
    info = tarfile.TarInfo(name)
    info.mode, info.size = mode, len(contents)
    layer.addfile(info, io.BytesIO(contents))


component, case, repo = sys.argv[1:]
with tempfile.TemporaryDirectory() as work:
    layout = Path(work) / "image"
    blobs = layout / "blobs/sha256"
    layers, diff_ids = [], []
    env = []
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as layer:
        if component == "flask":
            shutil.copytree("/opt/python", layout)
            base = read(json.loads((layout / "index.json").read_bytes())["manifests"][0])
            config = read(base["config"])
            layers = base["layers"]
            diff_ids = config["rootfs"]["diff_ids"]
            env = config["config"]["Env"] + ["PYTHONDONTWRITEBYTECODE=1", "PYTHONUNBUFFERED=1"]
            for wheel in sorted(Path("/opt/wheels").glob("*.whl")):
                with zipfile.ZipFile(wheel) as package:
                    for part in sorted(package.namelist()):
                        if part.endswith("/"):
                            continue
                        if part.startswith("/") or ".." in Path(part).parts:
                            raise ValueError(part)
                        add("usr/local/lib/python3.13/site-packages/" + part, package.read(part))
            for path in ["apps/analytics/flask/analytics.py", "monitoring/resource_exporter.py"]:
                add("app/"+Path(path).name, Path(path).read_bytes())
            cmd = ["/usr/local/bin/python", "/app/analytics.py"]
        else:
            blobs.mkdir(parents=True)
            cmd = ["/mtd-proxy" if component == "proxy" else "/analytics"]
            add(cmd[0][1:], Path("binary").read_bytes(), 0o755)
            (layout / "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}')
    diff_ids.append(digest(raw.getvalue()))
    layers.append(put("layer.v1.tar+gzip", gzip.compress(raw.getvalue(), mtime=0)))
    config = dict(os="linux", architecture="amd64",
                  config=dict(User="10001:10001", Entrypoint=cmd, Env=env,
                              Labels={"ssle.component": component, "ssle.case": case}),
                  rootfs=dict(type="layers", diff_ids=diff_ids))
    manifest = dict(schemaVersion=2, mediaType="application/vnd.oci.image.manifest.v1+json",
                    config=put("config.v1+json", encode(config)), layers=layers)
    ref = put("manifest.v1+json", encode(manifest))
    ref["annotations"] = {"org.opencontainers.image.ref.name": "candidate"}
    (layout / "index.json").write_bytes(encode(dict(schemaVersion=2, manifests=[ref])))
    tag = case + "-" + ref["digest"][7:23]
    subprocess.run(["skopeo", "copy", "--preserve-digests", "--dest-cert-dir", "/etc/ssle",
                    "--dest-authfile", "/root/.docker/config.json", "--digestfile", work+"/digest",
                    "oci:"+str(layout)+":candidate", "docker://"+repo+":"+tag], check=True)
    if Path(work+"/digest").read_text().strip() != ref["digest"]:
        raise RuntimeError("Manifest digest changed during publication")
    print(repo+"@"+ref["digest"])
