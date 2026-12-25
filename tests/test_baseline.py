"""Exercise the HTTP path against a fresh SQLite database on loopback."""
import tempfile
import threading
import unittest
from unittest.mock import patch

import requests
from werkzeug.serving import make_server

from apps import analytics, ingestion, storage


class BaselineTest(unittest.TestCase):
    def serve(self, app):
        server = make_server("127.0.0.1", 0, app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"

    def test_temperature_pipeline(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with patch.object(storage, "DB", directory.name + "/test.db"):
            storage.init_db()
            backend = self.serve(storage.app)
            with patch.object(ingestion, "STORAGE_URL", backend), patch.object(
                analytics, "STORAGE_URL", backend
            ), patch.object(analytics.LEASE, "path", directory.name + "/no-lease"):
                writer = self.serve(ingestion.app)
                reader = self.serve(analytics.app)
                for value in (20, 24, 28):
                    payload = {"device_id": "sensor-001", "temperature": value}
                    response = requests.post(f"{writer}/ingest", json=payload, timeout=5)
                    self.assertEqual(response.status_code, 200)
                    self.assertTrue(response.json()["stored"])
                stats = requests.get(f"{backend}/stats", timeout=5).json()
                self.assertEqual(stats, {"measurements": 3, "sum_temperature": 72})
                result = requests.get(f"{reader}/average", timeout=5)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["average_temperature"], 24)
                metrics = requests.get(f"{reader}/metrics", timeout=5)
                self.assertIn("analytics_requests_total", metrics.text)
