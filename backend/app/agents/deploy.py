"""Verify in-process models and optionally provision named Ollama specialists."""

import argparse
import re
from urllib.parse import urlsplit

import httpx

from app.agents.specialists import AGENTS
from app.config import settings
from app.services.widget_catalog import DASHBOARD_ALL_WIDGETS, KEYWORD_CATALOG, ROUTER_SYSTEM


def provision(client, specialist, base: str, *, replace: bool = False):
    name = specialist.llm
    if not re.fullmatch(r"c360-[a-z0-9-]+:v[0-9]+", name) or name == base:
        raise ValueError(
            "Provision only dedicated c360-<name>:v<number> tags. Custom models must already exist."
        )
    tags = client.get("/api/tags").raise_for_status().json()["models"]
    if not replace and any(row["name"] == name for row in tags):
        return "exists"
    result = client.post(
        "/api/create",
        json={
            "model": name,
            "from": base,
            "stream": False,
            "system": f"{specialist.instruction()} {ROUTER_SYSTEM}",
            "parameters": {"temperature": 0, "num_predict": 96},
        },
    ).raise_for_status()
    if result.json().get("status") != "success":
        raise RuntimeError(f"Could not provision {name}")
    client.post("/api/show", json={"model": name}).raise_for_status()
    return "installed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dashboard", choices=AGENTS, action="append")
    parser.add_argument(
        "--ollama", action="store_true", help="Create local named models from an installed base"
    )
    parser.add_argument(
        "--replace", action="store_true", help="Rebuild existing dedicated Ollama tags"
    )
    args = parser.parse_args()
    selected = [AGENTS[key] for key in args.dashboard or AGENTS]
    for agent in selected:
        for wid in DASHBOARD_ALL_WIDGETS[agent.dashboard]:
            if not any(
                agent.rank(phrase, []) and agent.rank(phrase, [])[0][0] == wid
                for phrase in KEYWORD_CATALOG[wid]
            ):
                raise RuntimeError(f"Local retrieval check failed for {wid}")
        print(
            f"{agent.name}  {agent.version}  {len(agent.examples)} catalog examples / {agent.training_count:,} fitted questions"
        )
    if args.ollama:
        url = urlsplit(settings.llm_base_url)
        if url.hostname not in {"localhost", "127.0.0.1", "ollama", "host.docker.internal", "::1"}:
            parser.error(
                "Automatic provisioning is limited to local Ollama. Configure externally managed models separately."
            )
        if len({a.llm for a in selected}) != len(selected):
            parser.error("Use a distinct Ollama model tag for each dashboard.")
        with httpx.Client(
            base_url=f"{url.scheme}://{url.netloc}", timeout=120, trust_env=False
        ) as client:
            for agent in selected:
                print(agent.llm, provision(client, agent, settings.llm_model, replace=args.replace))


if __name__ == "__main__":
    main()
