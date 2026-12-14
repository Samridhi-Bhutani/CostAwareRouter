"""Hardware and software environment record, stored with every evaluation run (Table III of the paper)."""
from __future__ import annotations

import os
import platform
import subprocess
from importlib import metadata
from typing import Dict

import psutil


def _ver(pkg: str):
    try:
        return metadata.version(pkg)
    except metadata.PackageNotFoundError:
        return None


def _gpu() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip().replace("\n", "; ")
    except Exception:   # noqa: BLE001
        pass
    return "No NVIDIA GPU detected (CPU inference, or a GPU nvidia-smi cannot see)"


def _cpu_name() -> str:
    name = platform.processor()
    if platform.system() == "Windows":
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Processor).Name"], capture_output=True, text=True, timeout=8)
            if out.stdout.strip():
                name = out.stdout.strip()
        except Exception:   # noqa: BLE001
            pass
    elif os.path.exists("/proc/cpuinfo"):
        for line in open("/proc/cpuinfo", encoding="utf-8", errors="ignore"):
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return name or "unknown"


def environment(models_info: Dict[str, object] | None = None) -> Dict[str, object]:
    battery = None
    try:
        b = psutil.sensors_battery()
        if b is not None:
            battery = {"plugged_in": b.power_plugged, "percent": b.percent}
    except Exception:   # noqa: BLE001
        pass
    env = {
        "cpu": _cpu_name(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / 1024 ** 3, 1),
        "gpu": _gpu(),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "python": platform.python_version(),
        "power": battery or "no battery detected (desktop or unavailable)",
        "packages": {p: _ver(p) for p in ("fastapi", "chromadb", "sentence-transformers", "torch", "sqlalchemy",
                                          "pymysql", "httpx", "psutil")},
    }
    if models_info:
        env["ollama_version"] = models_info.get("version")
        env["ollama_models"] = models_info.get("installed")
    return env
