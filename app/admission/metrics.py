import copy
import os

import psycopg
from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily

from utils import LIKELY_ACTIVE_STATUSES


DB_URL = os.environ["DB_URL"]


class HostStateCollector:
    def __init__(self, hosts):
        self.hosts = hosts

    def collect(self):
        hosts = copy.deepcopy(self.hosts)
        yield from self._collect_units(hosts)
        yield from self._collect_database_counts()
        yield from self._collect_hosts(hosts)

    def _collect_units(self, hosts):
        capacity_units = GaugeMetricFamily(
            "admission_units_capacity",
            "Total sandbox capacity in admission units",
        )
        capacity_units.add_metric([], hosts["total_units"])
        yield capacity_units

        free_units = GaugeMetricFamily(
            "admission_units_free",
            "Free sandbox capacity in admission units",
        )
        free_units.add_metric([], hosts["total_free_units"])
        yield free_units

    def _collect_database_counts(self):
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                cur.execute('''
                    SELECT
                        (
                            SELECT COUNT(*)
                            FROM "Sandbox"
                            WHERE status NOT IN ('deleted', 'deleting', 'failure')
                        ),
                        COUNT(*),
                        COUNT(*) FILTER (WHERE plan.price_cents = 0)
                    FROM "BillingSubs" sub
                    JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                    WHERE sub.paygate_status = ANY(%s)
                ''', (LIKELY_ACTIVE_STATUSES,))
                active_sandboxes, active_plans, free_plans = cur.fetchone()

        sandboxes = GaugeMetricFamily(
            "admission_sandboxes_active",
            "Number of active sandboxes",
        )
        sandboxes.add_metric([], active_sandboxes)
        yield sandboxes

        plans = GaugeMetricFamily(
            "admission_plans_active",
            "Number of active plans",
        )
        plans.add_metric([], active_plans)
        yield plans

        plans_free = GaugeMetricFamily(
            "admission_plans_free",
            "Number of active free plans",
        )
        plans_free.add_metric([], free_plans)
        yield plans_free

    def _collect_hosts(self, hosts):
        metrics = {
            "online": GaugeMetricFamily(
                "admission_host_online",
                "Whether the admission host is online",
                labels=["host", "provider"],
            ),
            "capacity_ram": GaugeMetricFamily(
                "admission_host_capacity_ram_gib",
                "Host RAM capacity in GiB",
                labels=["host", "provider"],
            ),
            "capacity_disk": GaugeMetricFamily(
                "admission_host_capacity_disk_gib",
                "Host disk capacity in GiB",
                labels=["host", "provider"],
            ),
            "usage_ram": GaugeMetricFamily(
                "admission_host_usage_ram_gib",
                "Host RAM usage in GiB",
                labels=["host", "provider"],
            ),
            "usage_disk": GaugeMetricFamily(
                "admission_host_usage_disk_gib",
                "Host disk usage in GiB",
                labels=["host", "provider"],
            ),
            "usage_cpu": GaugeMetricFamily(
                "admission_host_usage_cpu_ratio",
                "Host CPU usage as a ratio from 0 to 1",
                labels=["host", "provider"],
            ),
        }

        for host, entry in hosts["capacity"].items():
            labels = [host, entry["provider"]]
            metrics["online"].add_metric(labels, hosts["status"][host] == "online")

            capacity = entry["capacity"]
            if capacity:
                metrics["capacity_ram"].add_metric(labels, capacity["ram"])
                metrics["capacity_disk"].add_metric(labels, capacity["disk"])

            usage = hosts["usage"].get(host)
            if usage:
                metrics["usage_ram"].add_metric(labels, usage["ram"])
                metrics["usage_disk"].add_metric(labels, usage["disk"])
                metrics["usage_cpu"].add_metric(labels, usage["cpu"])

        yield from metrics.values()


def generate_metrics(hosts):
    registry = CollectorRegistry()
    registry.register(HostStateCollector(hosts))
    return generate_latest(registry)
