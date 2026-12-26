"""Export the current container's cgroup v2 counters without host mounts."""
from pathlib import Path

from prometheus_client import CollectorRegistry, start_http_server
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily


class ContainerResources:
    def __init__(self, root=Path("/sys/fs/cgroup")):
        self.root = root

    def collect(self):
        try:
            stats = dict(line.split() for line in (self.root / "cpu.stat").read_text().splitlines())
            seconds = int(stats["usage_usec"]) / 1_000_000
            memory = int((self.root / "memory.current").read_text())
        except (OSError, ValueError, KeyError):
            available = 0
        else:
            available = 1
            yield CounterMetricFamily("container_cpu_usage_seconds_total",
                                      "CPU time consumed by this cgroup", value=seconds)
            yield GaugeMetricFamily("container_memory_current_bytes",
                                    "Memory charged to this cgroup, including cache", value=memory)
        yield GaugeMetricFamily("resource_collection_up", "Readable CPU and memory counters",
                                value=available)


def start():
    registry = CollectorRegistry()
    registry.register(ContainerResources())
    start_http_server(8001, registry=registry)
    return registry
