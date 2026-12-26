"""Local Alertmanager notification log. No outbound integrations."""
import json

from flask import Flask, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024


@app.post("/alerts")
def receive():
    body = request.get_json()
    if not isinstance(body, dict) or not isinstance(body.get("alerts"), list):
        return "", 400
    if any(not isinstance(alert, dict) or alert.get("status") not in ("firing", "resolved")
           or not isinstance(alert.get("labels"), dict)
           or not isinstance(alert.get("annotations", {}), dict) for alert in body["alerts"]):
        return "", 400
    for alert in body["alerts"]:
        labels = alert.get("labels", {})
        print(json.dumps({
            "status": alert["status"],
            "alert": labels.get("alertname"),
            "severity": labels.get("severity"),
            "service": labels.get("service", labels.get("job")),
            "instance": labels.get("instance"),
            "started": alert.get("startsAt"),
            "summary": alert.get("annotations", {}).get("summary"),
        }), flush=True)
    return "", 204


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=9095, threaded=False)
