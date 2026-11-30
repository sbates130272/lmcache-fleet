#!/usr/bin/env python3
"""Assert a generated fleet with several coordinators is wired as pods.

Several coordinators are not a cluster: each tracks only the servers dealt to
it. A generator that pointed two coordinators at one set of servers, left a
coordinator without an exporter, or built an aggregator tree with no root would
start cleanly and report half a fleet, so the generated files are checked
rather than trusted.

    python3 scripts/check_pods.py <coordinators> <servers> <aggregators>

Run after gen_compose.py, from the repo root. Reads docker/docker-compose.yml
and monitoring/prometheus.yml; needs `docker compose` for the service list.
"""
import collections
import re
import subprocess
import sys

coordinators, servers, aggregators = (int(a) for a in sys.argv[1:4])
services = subprocess.run(
    ["docker", "compose", "-f", "docker/docker-compose.yml", "config", "--services"],
    capture_output=True, text=True, check=True).stdout.split()


def count(prefix):
    """Services named `prefix`, or `prefix-<n>` and so on."""
    return sum(s == prefix or s.startswith(prefix + "-") for s in services)


assert count("coordinator") == coordinators, services
assert count("directory-exporter") == coordinators, "one exporter per coordinator"
assert count("aggregator") == aggregators, services
assert "aggregator" in services, "the root aggregator keeps the bare name"

with open("docker/docker-compose.yml") as f:
    compose = f.read()
# Every server reports to exactly one coordinator, and they are dealt evenly.
pods = collections.Counter(re.findall(r"--coordinator-url http://([a-z0-9-]+):", compose))
assert sum(pods.values()) == servers, pods
assert len(pods) == coordinators, pods
assert max(pods.values()) - min(pods.values()) <= 1, pods
# Each exporter reads its own coordinator, not the first one.
polled = re.findall(r"COORDINATOR_URL: http://([a-z0-9-]+):", compose)
assert sorted(polled) == sorted(pods), (polled, sorted(pods))

with open("monitoring/prometheus.yml") as f:
    prometheus = f.read()
# The dashboard's whole-fleet row reads the one aggregator marked as root.
assert prometheus.count('root: "true"') == 1, "exactly one root aggregator"
assert prometheus.count('root: "false"') == aggregators - 1
assert prometheus.count('component: "coordinator"') == coordinators

print(f"pods ok: {servers} servers dealt across {coordinators} coordinators "
      f"({min(pods.values())}-{max(pods.values())} each), {coordinators} exporters, "
      f"{aggregators} aggregators with one root")
