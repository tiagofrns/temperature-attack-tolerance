"""Install Debian packages offline using the signed indices in the base image."""
import concurrent.futures
import hashlib
from pathlib import Path
import shlex
import subprocess as sp
from urllib.parse import unquote

incus = str(Path(__file__).resolve().parents[2] / "infra/incus/bin/incus")
cache = Path(__file__).resolve().parents[1] / ".local/debs"
cache.mkdir(parents=True, exist_ok=True)

def install(node, *packages):
    run = [incus, "exec", node, "--"]
    apt = [*run, "apt-get", "-y", "--no-install-recommends"]
    lines = sp.check_output([*apt, "--print-uris", "install", *packages], text=True)
    jobs = [shlex.split(s)[:2] for s in lines.splitlines() if s.startswith("'")]
    if not jobs:
        return
    names = [name.split("_")[0] for _,name in jobs]
    entries = sp.check_output([*run, "apt-cache", "show", *names], text=True)
    hashes = {}
    for entry in entries.split("\n\n"):
        fields = dict(line.split(": ",1) for line in entry.splitlines() if ": " in line and not line.startswith(" "))
        if 'Filename' in fields:
            hashes[fields['Filename']] = fields['SHA256']
    def fetch(job):
        url, name = job
        assert url.startswith("http://deb.debian.org/debian")
        digest = hashes[unquote(url.split('/',4)[4])]
        out = cache / name
        if not out.exists() or hashlib.sha256(out.read_bytes()).hexdigest()!=digest:
            sp.run(["curl","-fsSL","--retry","3","-o",out,url.replace("http://","https://")],check=True)
        if hashlib.sha256(out.read_bytes()).hexdigest()!=digest:
            raise RuntimeError("Package checksum mismatch: "+name)
        sp.run([incus,"file","push","--uid","0","--gid","0","--mode","0644",str(out),
                node+"/var/cache/apt/archives/"+name], check=True)
    with concurrent.futures.ThreadPoolExecutor(4) as executor:
        list(executor.map(fetch,jobs))
    sp.run([*apt,"--no-download","install",*packages],check=True)

if __name__ == "__main__":
    install("oci-registry", "nginx", "docker-registry")
    install("k3s-security", "iptables", "iproute2")
    install("build-server", "golang-go", "skopeo", "python3", "gcc", "libc6-dev")
