import json
import os
import re
import socket
import threading
from datetime import datetime, timezone
from flask import Flask, request, jsonify
import sqlite3
from pathlib import Path

app = Flask(__name__)
INSTANCE = socket.gethostname()
LOG_LOCK = threading.Lock()
DB = os.getenv(
    "DB_PATH",
    str(Path(__file__).with_name("temp_data.db"))
)


REFERENCE = os.getenv("STORAGE_REFERENCE") == "true"
if REFERENCE:
    DB = "/tmp/reference.db"


def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS temperatures (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        device_id TEXT,
        temperature REAL,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    if REFERENCE and not conn.execute("SELECT COUNT(*) FROM temperatures").fetchone()[0]:
        conn.executemany("INSERT INTO temperatures (device_id, temperature) VALUES (?, ?)",
                         [("reference", value) for value in (20, 24, 28)])
    conn.commit()
    conn.close()


@app.route('/store', methods=['POST'])
def store():
    if REFERENCE:
        return jsonify(error="Reference dataset is read-only"), 403
    data = request.get_json()
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("INSERT INTO temperatures (device_id, temperature) VALUES (?, ?)",
        (data["device_id"], data["temperature"]))
    conn.commit()
    conn.close()
    return jsonify({"status": "stored"}), 200


@app.after_request
def record_stats(response):
    # Probes and independent reference reads have no proxy request ID.
    rid = request.headers.get('X-Request-ID', '')
    if request.endpoint == 'stats' and re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', rid):
        event = {
            'time': datetime.now(timezone.utc).isoformat(), 'msg': 'stats',
            'request_id': rid, 'path': '/stats', 'status': response.status_code,
            'analytics_pod': request.headers.get('X-Analytics-Pod', '')[:253],
            'storage_pod': INSTANCE,
        }
        # Concurrent Flask workers must not interleave JSON and its line ending.
        with LOG_LOCK:
            print(json.dumps(event), flush=True)
        if response.status_code == 200:
            response.headers['X-Storage-Request-ID'] = rid
            response.headers['X-Storage-Pod'] = INSTANCE
    return response


@app.route('/stats', methods=['GET'])
def stats():
    conn = sqlite3.connect(DB)

    count, total = conn.execute(
        "SELECT COUNT(temperature), SUM(temperature) FROM temperatures"
    ).fetchone()

    conn.close()

    return jsonify({
        "measurements": count,
        "sum_temperature": total if total is not None else 0
    })

if __name__ == '__main__':
    init_db()
    import resource_exporter
    resource_exporter.start()
    app.run(host="0.0.0.0", port=5002)
