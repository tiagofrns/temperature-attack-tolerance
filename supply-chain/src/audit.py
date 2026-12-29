"""One current sample per component and check type. Keep the full journal locally."""
from datetime import datetime, timezone
import json
import subprocess
import sys
from lab import LOCAL, node, ref


def record(label, decision, reason, *, kind="candidate", result=""):
    now = datetime.now(timezone.utc)
    event = dict(integration="ssle_release", component=label, decision=decision, reason=reason,
                 kind=kind, result=result, digest=ref(label).split("@")[1], timestamp=now.isoformat())
    print(label, decision, reason, result, flush=True)
    with (LOCAL/"decisions.jsonl").open("a") as out:
        out.write(json.dumps(event)+"\n")
    # Keep unsuccessful publications separate from the images actually serving traffic.
    job = "ssle_candidate" if kind == "candidate" else "ssle_release"
    fields = ",".join(key+"="+json.dumps(event[key]) for key in ("decision","reason","kind","result"))
    metric = f'ssle_release_timestamp_seconds{{{fields}}} {now.timestamp()}\n'
    try:
        node("prometheus-container","sh","-ec","cat >>/var/log/alert-bridge/events.jsonl",
             data=json.dumps(event)+"\n")
    except subprocess.SubprocessError:
        print("Wazuh forwarding unavailable", file=sys.stderr)
    try:
        node("prometheus-container","curl","-fsS","-m","5","-X","PUT","--data-binary","@-",
             f"http://127.0.0.1:9091/metrics/job/{job}/component/{label}", data=metric)
    except subprocess.SubprocessError:
        print("Pushgateway unavailable, decision retained locally",file=sys.stderr)
