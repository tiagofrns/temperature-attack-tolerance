"""Install the temperature client alerts alongside the existing Incus rule files."""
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
    if old_rules == rule_text and updated == old_config:
        print("Regras do cliente já instaladas.")
        return
    try:
        rules.write_text(rule_text)
        rules.chmod(0o644)
        config.write_text(updated)
        subprocess.run(["promtool", "check", "config", str(config)], check=True)
        subprocess.run(["systemctl", "reload", "prometheus"], check=True)
    except Exception:
        config.write_text(old_config)
        if old_rules is None:
            rules.unlink(missing_ok=True)
        else:
            rules.write_text(old_rules)
        subprocess.run(["systemctl", "reload", "prometheus"], check=False)
        raise


if __name__ == "__main__":
    install()
