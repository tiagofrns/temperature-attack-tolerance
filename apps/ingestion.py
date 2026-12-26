"""Forward readings to Storage using the Compose service name."""
import os

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)
STORAGE_URL = os.getenv("STORAGE_URL", "http://127.0.0.1:5002").rstrip("/")


@app.post("/ingest")
def ingest():
    data = request.get_json()
    try:
        response = requests.post(f"{STORAGE_URL}/store", json=data, timeout=5)
    except requests.RequestException:
        return jsonify(stored=False, error="Storage unavailable"), 502
    if response.status_code != 200:
        return jsonify(stored=False, error="Storage did not confirm the write"), response.status_code
    return jsonify(stored=True)


if __name__ == "__main__":
    import resource_exporter
    resource_exporter.start()
    app.run(host="0.0.0.0", port=5001)
