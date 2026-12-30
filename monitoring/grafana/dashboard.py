"""Bundle readable panel sources for Grafana file provisioning."""
import json
from pathlib import Path

here = Path(__file__).resolve().parent
prometheus = {"type": "prometheus", "uid": "prometheus"}


def series(ref, expression, legend):
    return {
        "refId": ref, "datasource": prometheus, "expr": expression,
        "legendFormat": legend, "range": True, "instant": False, "interval": "15s",
    }


datasource = {"type": "yesoreyeram-infinity-datasource", "uid": "mtd-route"}
dashboard = {
    "uid": "mtd", "title": "MTD Request Flow", "schemaVersion": 41,
    "editable": False, "tags": ["K3s", "MTD"], "timezone": "browser",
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
            "renderMode": "everyRow", "content": '<div class="mtd-route" lang="en-GB"></div>',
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

def chart(panel_id, title, description, x, y, unit, queries, decimals, *, temperature=False):
    """Use the same compact layout, colours and axes across the dashboard."""
    colors = ("#225e93", "#a14c23", "#217769", "#74518e")
    fields = {"unit": unit, "decimals": decimals,
              "custom": {"lineWidth": 2, "showPoints": "never", "spanNulls": False}}
    if not temperature:
        fields["min"] = 0
    overrides, targets = [], []
    for index, (legend, expression) in enumerate(queries):
        ref = chr(65 + index)
        targets.append(series(ref, expression, legend))
        props = [{"id": "color", "value": {"mode": "fixed", "fixedColor": colors[index]}}]
        if temperature and index == 1:
            # Dots remain visible on the reference line when the two values agree.
            props += [{"id": "custom.showPoints", "value": "always"},
                      {"id": "custom.pointSize", "value": 4},
                      {"id": "custom.lineWidth", "value": 0}]
        overrides.append({"matcher": {"id": "byFrameRefID", "options": ref}, "properties": props})
    return {
        "id": panel_id, "type": "timeseries", "title": title, "description": description,
        "gridPos": {"x": x, "y": y, "w": 12, "h": 7},
        "datasource": prometheus, "targets": targets,
        "fieldConfig": {"defaults": fields, "overrides": overrides},
        "options": {"legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"},
                    "tooltip": {"mode": "multi", "hideZeros": False}},
    }


def resources(metric, scale):
    groups = [
        ("Proxy", 'namespace="proxy",app="proxy"'),
        ("Analytics", 'namespace="analytics",app=~"flask|go|rust"'),
        ("Storage", 'namespace="core",app="storage"'),
        ("Client", 'namespace="core",app="temperature-client"'),
    ]
    return [(label, f'sum({metric}{{job="resources",{selector}}} and on(job,instance) '
                    f'(resource_collection_up{{job="resources"}} == 1)) {scale}')
            for label, selector in groups]


dashboard["panels"].extend([
    chart(4, "Temperature · client checks",
          "Expected from two stable Storage snapshots. Observed is the client's response. "
          "Each 15 s scrape samples the latest check. Missing values are left blank.",
          0, 21, "celsius", [
              ("Expected", 'client_expected_temperature_celsius{job="client"}'),
              ("Observed", 'client_observed_temperature_celsius{job="client"}'),
          ], 2, temperature=True),
    chart(5, "Requests and errors per second",
          "One-minute rates. Total includes all completed GET /average calls. HTTP errors are "
          "4xx and 5xx responses. Client failures include transport, HTTP, invalid responses and "
          "wrong averages. The two error series may overlap. Inconclusive checks are excluded.",
          12, 21, "reqps", [
              ("All requests", 'sum(rate(mtd_requests_total{job="analytics"}[1m]))'),
              ("HTTP errors", 'sum(rate(mtd_requests_total{job="analytics",class=~"4xx|5xx"}[1m]))'),
              ("Client failures", 'sum(rate(client_requests_total{job="client",'
               'outcome=~"http_error|connection_error|invalid_response|timeout|wrong_average"}[1m]))'),
          ], 3),
    chart(6, "CPU usage", "Millicores per service. Analytics sums all Flask, Go and Rust replicas.",
          0, 28, "suffix: mCPU", resources("container_cpu_usage_cores", "* 1000"), 1),
    chart(7, "RAM usage", "Working set per service. Analytics sums all Flask, Go and Rust replicas.",
          12, 28, "suffix: MiB", resources("container_memory_working_set_bytes", "/ 1048576"), 1),
])

destination = here / ".generated"
destination.mkdir(exist_ok=True)
(destination / "route.json").write_text(json.dumps(dashboard, ensure_ascii=False))
