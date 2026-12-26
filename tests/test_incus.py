"""Incus checks use the recovered dataset and must reject stale or missing data."""
import unittest
from unittest.mock import patch

from monitoring import check


class IncusCheckTests(unittest.TestCase):
    def setUp(self):
        jobs = ("analytics", "client", "dns_client", "health", "mail-security",
                "prometheus", "pushgateway", "resources")
        self.targets = [{"labels": {"job": job}, "health": "up"} for job in jobs]
        self.rules = [{"name": name, "health": "ok"} for name in
                      ("AnalyticsWrongAverage", "ClientStalled", "ClientRequestFailed",
                       "ClientValidationUnavailable")]

    def run_check(self, missing=None):
        def get(path, host):
            self.assertEqual(host, "10.171.72.21")
            if path.endswith("/targets"):
                return {"data": {"activeTargets": self.targets}}
            return {"data": {"groups": [{"name": "project2-client", "rules": self.rules}]}}

        def query(expr, host):
            self.assertEqual(host, "10.171.72.21")
            if expr.startswith("ALERTS") or (missing and missing in expr):
                return []
            n = 4 if expr.startswith("service_up") else 1
            return [{"value": [1, "25.42"]}] * n

        with patch.object(check, "get", get), patch.object(check, "query", query):
            return check.check_incus()

    def test_recovered_mean(self):
        self.assertIsNone(self.run_check())

    def test_wrong_average_or_stale_client(self):
        for metric in ("client_expected_temperature_celsius", "client_last_probe_timestamp_seconds"):
            with self.subTest(metric=metric):
                self.assertIsNotNone(self.run_check(metric))

    def test_missing_alert_or_down_service(self):
        self.rules[0]["health"] = "err"
        self.assertIn("AnalyticsWrongAverage", self.run_check())
        self.targets[1]["health"] = "down"
        self.assertIn("client", self.run_check())
