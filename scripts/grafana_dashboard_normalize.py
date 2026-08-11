#!/usr/bin/env python3

import argparse
import json
from pathlib import Path


DATASOURCE = "${DS_PROMETHEUS}"


def normalize_datasources(value):
    if isinstance(value, dict):
        datasource = value.get("datasource")
        if isinstance(datasource, dict) and datasource.get("type") == "prometheus":
            datasource["uid"] = DATASOURCE
        elif isinstance(datasource, str):
            value["datasource"] = DATASOURCE

        for child in value.values():
            normalize_datasources(child)
    elif isinstance(value, list):
        for child in value:
            normalize_datasources(child)


parser = argparse.ArgumentParser(description="Make a Grafana dashboard portable.")
parser.add_argument("input", type=Path, help="downloaded dashboard (read only)")
parser.add_argument("output", type=Path, help="normalized dashboard to create")
args = parser.parse_args()

if args.input.resolve() == args.output.resolve():
    parser.error("input and output must be different files")

dashboard = json.loads(args.input.read_text())

normalize_datasources(dashboard)
dashboard["id"] = None
dashboard["uid"] = None
dashboard["version"] = 1
dashboard["__inputs"] = [
    {
        "name": "DS_PROMETHEUS",
        "label": "Prometheus",
        "type": "datasource",
        "pluginId": "prometheus",
        "pluginName": "Prometheus",
    }
]

args.output.write_text(json.dumps(dashboard, indent=2) + "\n")
