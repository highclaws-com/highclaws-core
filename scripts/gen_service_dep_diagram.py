#!/usr/bin/env python3
"""Generate ServiceDependency.html from sandbox_server.yml and a Mermaid HTML template."""

import argparse
import sys
from pathlib import Path

import yaml


def parse_services(yaml_path: Path) -> dict[str, list[str]]:
    """Parse the compose YAML and return {service_name: [dependency, ...]}."""
    with open(yaml_path) as f:
        data = yaml.safe_load(f)

    services: dict[str, list[str]] = {}
    for name, cfg in data.get("services", {}).items():
        deps: list[str] = []
        depends_on = cfg.get("depends_on")
        if isinstance(depends_on, list):
            deps = list(depends_on)
        elif isinstance(depends_on, dict):
            deps = list(depends_on.keys())
        services[name] = deps
    return services


def build_mermaid_graph(services: dict[str, list[str]]) -> list[str]:
    """Build Mermaid graph lines. Unattached services link to ROOT."""
    lines: list[str] = [
        "graph TD",
        "    ROOT((ROOT))",
    ]

    sandbox_env_deps = sorted(services.get("sandbox_env", []))
    if sandbox_env_deps:
        lines.append('    subgraph SANDBOX_ENV_DEPS["sandbox direct dependencies"]')
        lines.append("        direction LR")
        for dep in sandbox_env_deps:
            lines.append(f"        {dep}")
        lines.append("    end")

    for name, deps in sorted(services.items()):
        if not deps:
            lines.append(f"    ROOT --> {name}")
        else:
            for dep in sorted(deps):
                lines.append(f"    {dep} --> {name}")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-y", "--yaml",
        default=Path("sandbox_server.yml"),
        type=Path,
        help="Path to docker-compose YAML (default: sandbox_server.yml)",
    )
    parser.add_argument(
        "-t", "--template",
        default=Path("scripts/ServiceDependency.template.html"),
        type=Path,
        help="Path to HTML template",
    )
    parser.add_argument(
        "-o", "--output",
        default=Path("ServiceDependency.html"),
        type=Path,
        help="Output HTML file (default: ServiceDependency.html)",
    )
    args = parser.parse_args()

    if not args.yaml.exists():
        sys.exit(f"Error: YAML file not found: {args.yaml}")
    if not args.template.exists():
        sys.exit(f"Error: Template not found: {args.template}")

    services = parse_services(args.yaml)
    graph = build_mermaid_graph(services)
    graph_block = "\n".join(graph)

    template = args.template.read_text()
    html = template.replace("{{MERMAID_GRAPH}}", graph_block)
    args.output.write_text(html)

    edge_count = sum(max(len(deps), 1) for deps in services.values())
    print(f"Generated {args.output} with {len(services)} services and {edge_count} edges.")


if __name__ == "__main__":
    main()
