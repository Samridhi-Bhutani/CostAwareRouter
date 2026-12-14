"""Prints the hardware/software environment as a Markdown table for Table III of the paper.

Run on the experiment machine with Ollama running:
    python scripts/record_environment.py
The same record is stored automatically with every evaluation run (eval_runs.environment).
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.config import get_settings                       # noqa: E402
from backend.app.models.ollama_client import list_models          # noqa: E402
from backend.app.telemetry.metrics import environment             # noqa: E402


def main():
    s = get_settings()
    models = asyncio.run(list_models())
    env = environment(models)
    by_name = {m["name"]: m for m in models.get("installed", [])}

    def model_row(tag):
        m = by_name.get(tag)
        return f"{tag}, {m['parameter_size']}, {m['quantization']}" if m else f"{tag} (NOT INSTALLED)"

    rows = [
        ("Processor (model, physical/logical cores)", f"{env['cpu']} ({env['physical_cores']}/{env['logical_cores']})"),
        ("GPU and VRAM", env["gpu"]),
        ("Memory (RAM)", f"{env['ram_gb']} GB"),
        ("Operating system", env["os"]),
        ("Power state", json.dumps(env["power"]) if isinstance(env["power"], dict) else env["power"]),
        ("Python / Ollama", f"{env['python']} / {models.get('version') or 'Ollama not reachable'}"),
        ("Small Qwen (tag, parameters, quantization)", model_row(s.small_model)),
        ("Large Qwen (tag, parameters, quantization)", model_row(s.large_model)),
        ("Embedding model / sentence-transformers", f"{s.embedding_model} / {env['packages'].get('sentence-transformers')}"),
        ("ChromaDB", env["packages"].get("chromadb")),
        ("FastAPI / SQLAlchemy / PyMySQL", f"{env['packages'].get('fastapi')} / {env['packages'].get('sqlalchemy')} / "
                                           f"{env['packages'].get('pymysql')}"),
        ("Storage type", "fill in manually (SSD/NVMe/HDD)"),
    ]
    print("| Item | Value |\n|---|---|")
    for k, v in rows:
        print(f"| {k} | {v} |")


if __name__ == "__main__":
    main()
