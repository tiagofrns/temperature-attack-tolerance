"""Bundle readable panel sources for Grafana file provisioning."""
import json
from pathlib import Path

here = Path(__file__).resolve().parent
prometheus = {"type": "prometheus", "uid": "ssle-prom"}


def series(ref, expression, legend):
    return {
        "refId": ref, "datasource": prometheus, "expr": expression,
        "legendFormat": legend, "range": True, "instant": False, "interval": "15s",
    }


datasource = {"type": "yesoreyeram-infinity-datasource", "uid": "ssle-route"}
dashboard = {
    "uid": "ssle-mtd", "title": "SSLE MTD Request Flow", "schemaVersion": 41,
    "editable": False, "tags": ["SSLE", "K3s", "MTD"], "timezone": "browser",
    "time": {"from": "now-5m", "to": "now"}, "refresh": "2s",
    "timepicker": {"hidden": True, "refresh_intervals": ["2s", "5s", "10s"]},
    "panels": [{
        "id": 1, "type": "marcusolsson-dynamictext-panel", "title": "",
        "transparent": True, "gridPos": {"x": 0, "y": 0, "w": 24, "h": 15},
        "datasource": datasource,
        "targets": [{
            "refId": "A", "datasource": datasource, "source": "url", "type": "json",
            "url": "http://10.171.72.74:30503/mtd", "url_options": {"method": "GET"},
            "parser": "backend", "format": "table",
            "root_selector": "",
            "columns": [{"selector": "active", "text": "active", "type": "string"}],
        }],
        "options": {
            "renderMode": "everyRow", "content": '<div class="ssle-route" lang="en-GB"></div>',
            "defaultContent": "No telemetry from the MTD proxy. Check the connection to K3s.",
            "afterRender": (here / "panel.js").read_text(),
            "styles": (here / "panel.css").read_text(),
        },
    }, {
        "id": 2, "type": "state-timeline", "title": "Active backend · Prometheus (15 s)",
        "description": "Sampled every 15 seconds. Open Rotations for the exact change times recorded by the proxy.",
        "gridPos": {"x": 0, "y": 15, "w": 12, "h": 6},
        "datasource": prometheus,
        "targets": [
            series(ref, f'mtd_backend_active{{job="analytics",backend="{name.lower()}"}} '
                   'and on(job,instance) (up{job="analytics"} == 1)', name)
            for ref, name in zip("ABC", ("Flask", "Go", "Rust"))
        ],
        "fieldConfig": {"defaults": {
            "mappings": [{"type": "value", "options": {
                "0": {"text": "Inactive", "color": "#e9edf1", "index": 0},
                "1": {"text": "Active", "color": "#286699", "index": 1},
            }}],
            "custom": {"lineWidth": 0, "fillOpacity": 100, "spanNulls": False},
        }, "overrides": []},
        "options": {"mergeValues": True, "showValue": "never", "rowHeight": 0.6,
                    "legend": {"showLegend": False}, "tooltip": {"mode": "single"}},
    }, {
        "id": 3, "type": "timeseries", "title": "Client latency · Prometheus",
        "description": "Rolling 1-minute mean and estimated 95th percentile of the monitoring client's /average requests. Excludes reference reads. The table shows individual proxy durations.",
        "gridPos": {"x": 12, "y": 15, "w": 12, "h": 6},
        "datasource": prometheus,
        "targets": [
            series("A", '1000 * sum(rate(client_request_duration_seconds_sum{job="client"}[1m])) '
                   '/ sum(rate(client_request_duration_seconds_count{job="client"}[1m]))', "Mean (1 min)"),
            series("B", '1000 * histogram_quantile(0.95, sum by (le) '
                   '(rate(client_request_duration_seconds_bucket{job="client"}[1m])))', "p95 (1 min)"),
        ],
        "fieldConfig": {
            "defaults": {"unit": "ms", "min": 0, "decimals": 2,
                         "color": {"mode": "fixed", "fixedColor": "#225e93"},
                         "custom": {"lineWidth": 2, "showPoints": "never", "spanNulls": False}},
            "overrides": [{"matcher": {"id": "byFrameRefID", "options": "B"},
                           "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "#98602d"}}]}],
        },
        "options": {"legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"},
                    "tooltip": {"mode": "multi"}},
    }],
}
destination = here / ".generated"
destination.mkdir(exist_ok=True)
(destination / "route.json").write_text(json.dumps(dashboard, ensure_ascii=False))
