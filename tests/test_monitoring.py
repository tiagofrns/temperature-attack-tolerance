import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

from apps import analytics, storage
from apps.resource_exporter import ContainerResources
from monitoring import client, health_exporter, receiver


def reply(data, status=200):
    response = Mock(status_code=status)
    response.json.return_value = data
    return response


class ClientTests(unittest.TestCase):
    def test_reference_checks_the_value_even_on_http_200(self):
        for value, expected in [(24, "success"), (95, "wrong_average"), (24.01, "wrong_average"),
                                (None, "invalid_response"), (True, "invalid_response"),
                                ("24", "invalid_response"), (float("nan"), "invalid_response")]:
            with self.subTest(value=value), patch.object(
                requests, "get", return_value=reply({"average_temperature": value})
            ) as get:
                self.assertEqual(client.probe("app", "stats", fixed=True), expected)
                self.assertEqual(get.call_count, 1)

    def test_live_snapshot(self):
        stats = {"measurements": 3, "sum_temperature": 72}
        changed = {"measurements": 4, "sum_temperature": 99}
        empty = {"measurements": 0, "sum_temperature": 0}
        for before, value, after, expected in [
            (stats, 24, stats, "success"), (stats, 95, stats, "wrong_average"),
            (stats, 24.75, changed, "data_changed"), (stats, 24, {}, "reference_unavailable"),
            (empty, None, empty, "no_data"), (stats, None, stats, "invalid_response")
        ]:
            with self.subTest(outcome=expected), patch.object(requests, "get", side_effect=[
                reply(before), reply({"average_temperature": value}), reply(after)
            ]):
                self.assertEqual(client.probe("app", "stats"), expected)

    def test_failure_categories(self):
        for failure, expected in [(requests.Timeout(), "timeout"),
                                  (requests.ConnectionError(), "connection_error"),
                                  (reply({}, 429), "http_error"), (reply({}), "invalid_response")]:
            with self.subTest(outcome=expected), patch.object(requests, "get", side_effect=[failure]):
                self.assertEqual(client.probe("app", "stats", fixed=True), expected)


class RateLimitTests(unittest.TestCase):
    def load(self, enabled, limit):
        spec = importlib.util.spec_from_file_location("test_analytics", analytics.__file__)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"ANALYTICS_RATE_LIMIT_ENABLED": enabled,
                                     "ANALYTICS_RATE_LIMIT_PER_SECOND": limit}):
            spec.loader.exec_module(module)
        return module

    def test_rate_limit_has_no_effect_on_health(self):
        for enabled, expected in [("true", 429), ("false", 200)]:
            module = self.load(enabled, "1")
            with module.app.test_client() as http, patch.object(
                module, "fetch_average", return_value={"average_temperature": 24}
            ):
                self.assertEqual(http.get("/average").status_code, 200)
                self.assertEqual(http.get("/healthz").status_code, 200)
                self.assertEqual(http.get("/average").status_code, expected)
                self.assertIn(b"analytics_rate_limit_per_second", http.get("/metrics").data)

    def test_invalid_budget_or_switch_is_rejected(self):
        for enabled, limit in [("yes", "5"), ("true", "0"), ("true", "bad")]:
            with self.assertRaises(ValueError):
                self.load(enabled, limit)


class ExporterTests(unittest.TestCase):
    def test_cgroup_counters_and_unavailable_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exporter = ContainerResources(root)
            def samples():
                return {s.name: s.value for m in exporter.collect() for s in m.samples}
            self.assertEqual(samples(), {"resource_collection_up": 0})
            (root / "cpu.stat").write_text("usage_usec 1250000\n")
            (root / "memory.current").write_text("4000000")
            self.assertEqual(samples(), {"resource_collection_up": 1,
                                         "container_cpu_usage_seconds_total": 1.25,
                                         "container_memory_current_bytes": 4000000})
            (root / "cpu.stat").write_text("invalid")
            self.assertEqual(samples(), {"resource_collection_up": 0})

    def test_health_checks_do_not_consume_the_average_budget(self):
        with patch.object(requests, "get", return_value=reply({"status": "ok"})):
            self.assertEqual(health_exporter.probe("analytics", "http", "test"), 1)
        with patch.object(requests, "get", side_effect=requests.Timeout()):
            self.assertEqual(health_exporter.probe("analytics", "http", "test"), 0)

    def test_reference_database_is_repeatable_and_read_only(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(storage, "REFERENCE", True), \
                patch.object(storage, "DB", folder + "/reference.db"):
            storage.init_db()
            storage.init_db()
            http = storage.app.test_client()
            self.assertEqual(http.post("/store", json={}).status_code, 403)
            self.assertEqual(http.get("/stats").json, {"measurements": 3, "sum_temperature": 72})

    def test_webhook_logs_per_alert_status(self):
        statuses = ["firing", "resolved"]
        with patch("builtins.print") as output:
            result = receiver.app.test_client().post("/alerts", json={
                "alerts": [{"labels": {"alertname": "Test"}, "status": s} for s in statuses]})
            self.assertEqual(result.status_code, 204)
            for call, status in zip(output.call_args_list, statuses, strict=True):
                self.assertIn(status, call.args[0])
