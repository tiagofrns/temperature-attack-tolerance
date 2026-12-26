import os
import random
import time

import requests
from prometheus_client import Gauge


def send_temp():
    import resource_exporter
    registry = resource_exporter.start()
    last_write = Gauge("sensor_last_success_timestamp_seconds",
                       "Time of the last acknowledged reading", registry=registry)
    url = os.getenv("INGESTION_URL", "http://127.0.0.1:5001/ingest")
    while True:
        payload = {"device_id": "sensor-001", "temperature": round(random.uniform(20, 30), 2)}
        try:
            response = requests.post(url, json=payload, timeout=(1, 6))
            response.raise_for_status()
            if response.json().get("stored") is True:
                last_write.set_to_current_time()
        except (requests.RequestException, ValueError, AttributeError) as error:
            print("Reading failed:", error)
        time.sleep(5)


if __name__ == "__main__":
    send_temp()
