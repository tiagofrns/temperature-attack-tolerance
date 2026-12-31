"""Install client alerts and update the two existing Incus rate-limit rules."""
from pathlib import Path
import subprocess

import yaml


def client_rules(document):
    wanted = {"ClientStalled", "AnalyticsWrongAverage", "ClientRequestFailed",
              "ClientValidationUnavailable"}
    selected = [rule for group in document["groups"] for rule in group["rules"]
                if rule.get("alert") in wanted]
    if len(selected) != len(wanted) or {r["alert"] for r in selected} != wanted:
        raise ValueError("Missing or duplicate temperature client rules")
    return {"groups": [{"name": "temperature-client", "rules": selected}]}


def rate_limit_rules(text, alert):
    # Keep Incus-specific routing labels, thresholds and other bridge conditions.
    expressions = {
        "AnalyticsRateLimitRejections": 'sum(rate(analytics_requests_total{status="429"}[1m])) > 0',
        "AnalyticsClientImpact": 'sum(increase({__name__=~"analytics_requests_total",job=~"analytics",status="429"}[1m]))',
    }
    counter = 'increase(mtd_rate_limit_rejections_total{job="analytics"}[1m])'
    replacement = f"sum({counter})" if alert == "AnalyticsClientImpact" else f"{counter} > 0"
    previous = expressions[alert]
    matches = [r for g in yaml.safe_load(text)["groups"] for r in g["rules"]
               if r.get("alert") == alert]
    if len(matches) != 1:
        raise ValueError(f"Expected one {alert} rule")
    expr = matches[0]["expr"]
    if replacement in expr and previous not in expr:
        return text
    if previous not in expr or text.count(previous) != 1:
        raise ValueError(f"Review the existing expression for {alert}")
    return text.replace(previous, replacement)


def install():
    source = yaml.safe_load(Path("/root/client-alerts.yml").read_text())
    rule_text = yaml.safe_dump(client_rules(source), sort_keys=False)
    config = Path("/etc/prometheus/prometheus.yml")
    rules = config.with_name("temperature-client.yml")
    old_config = config.read_text()
    old_rules = rules.read_text() if rules.exists() else None
    data = yaml.safe_load(old_config)
    if str(rules) not in data["rule_files"]:
        data["rule_files"].append(str(rules))
        updated = yaml.safe_dump(data, sort_keys=False)
    else:
        updated = old_config
    changes = {rules: (old_rules, rule_text), config: (old_config, updated)}
    for filename, alert in (("alerts.yml", "AnalyticsRateLimitRejections"),
                            ("bridge_alerts.yml", "AnalyticsClientImpact")):
        path = config.with_name(filename)
        old = path.read_text()
        changes[path] = (old, rate_limit_rules(old, alert))
    changes = {p: pair for p, pair in changes.items() if pair[0] != pair[1]}
    if not changes:
        print("Rules already installed.")
        return
    try:
        for path, (old, new) in changes.items():
            path.write_text(new)
            if old is None:
                path.chmod(0o644)
        subprocess.run(["promtool", "check", "config", str(config)], check=True)
        subprocess.run(["systemctl", "reload", "prometheus"], check=True)
    except Exception:
        for path, (old, _) in changes.items():
            if old is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(old)
        subprocess.run(["systemctl", "reload", "prometheus"], check=False)
        raise


if __name__ == "__main__":
    install()
