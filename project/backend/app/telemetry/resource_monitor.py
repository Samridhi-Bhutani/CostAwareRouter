"""Resource measurement with psutil.

Monitored processes (documented in the README):
  * "ollama"  : every process whose name contains "ollama" (server, model runners) and their children.
                Ollama runs outside FastAPI, so this is where model memory lives.
  * "backend" : the FastAPI process itself (embedding model, ChromaDB, routing).

Peak RAM is the peak of the summed resident set size (RSS) of the Ollama process tree plus
the backend process, sampled every 50 ms during the measured section. RSS is system memory only:
when Ollama runs a model on the GPU, the weights and KV cache live in GPU memory (VRAM), so peak
VRAM is reported separately. VRAM is read device-wide through NVML (per-process GPU memory is not
available under the Windows WDDM driver), so it includes every resident model and other GPU users;
the baseline at the start of the section is reported alongside the peak. CPU seconds are the
user+system CPU time consumed by the same processes during the section. CPU seconds are a
computational resource proxy only; they are not an energy measurement.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from ipaddress import ip_address
from typing import Dict, List, Optional
from urllib.parse import urlsplit

import psutil

_SAMPLE_S = 0.05

try:   # NVIDIA GPU memory (optional: absent on CPU-only machines)
    import pynvml
    pynvml.nvmlInit()
    _GPU = pynvml.nvmlDeviceGetHandleByIndex(0)
except Exception:   # noqa: BLE001
    _GPU = None


def is_local_ollama(ollama_host: str) -> bool:
    host = urlsplit(ollama_host).hostname
    try:
        return host == "localhost" or ip_address(host).is_loopback
    except ValueError:
        return False


def _vram_mb():
    if _GPU is None:
        return None
    try:
        return pynvml.nvmlDeviceGetMemoryInfo(_GPU).used / (1024 * 1024)
    except Exception:   # noqa: BLE001
        return None


def _ollama_processes() -> List[psutil.Process]:
    procs: Dict[int, psutil.Process] = {}
    for p in psutil.process_iter(["name", "pid"]):
        try:
            name = (p.info.get("name") or "").lower()
            if "ollama" in name:
                procs[p.pid] = p
                for child in p.children(recursive=True):
                    procs[child.pid] = child
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return list(procs.values())


def _cpu_seconds(procs: List[psutil.Process]) -> float:
    total = 0.0
    for p in procs:
        try:
            t = p.cpu_times()
            total += t.user + t.system
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total


def _rss_mb(procs: List[psutil.Process]) -> float:
    total = 0
    for p in procs:
        try:
            total += p.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total / (1024 * 1024)


@dataclass
class ResourceSample:
    peak_ram_mb: Optional[float] = None
    peak_ollama_rss_mb: Optional[float] = None
    peak_backend_rss_mb: Optional[float] = None
    cpu_seconds: Optional[float] = None
    ollama_cpu_seconds: Optional[float] = None
    backend_cpu_seconds: Optional[float] = None
    ollama_processes: int = 0
    peak_vram_mb: Optional[float] = None
    baseline_vram_mb: Optional[float] = None
    notes: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, object]:
        return {
            "peak_ram_mb": self.peak_ram_mb,
            "peak_ollama_rss_mb": self.peak_ollama_rss_mb,
            "peak_backend_rss_mb": self.peak_backend_rss_mb,
            "cpu_seconds": self.cpu_seconds,
            "ollama_cpu_seconds": self.ollama_cpu_seconds,
            "backend_cpu_seconds": self.backend_cpu_seconds,
            "ollama_processes": self.ollama_processes,
            "peak_vram_mb": self.peak_vram_mb,
            "baseline_vram_mb": self.baseline_vram_mb,
            "notes": self.notes,
        }


class ResourceMonitor:
    """Context manager measuring peak RSS and CPU seconds over a code section."""

    def __init__(self, ollama_host: str) -> None:
        self.local_ollama = is_local_ollama(ollama_host)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._backend = psutil.Process()
        self._ollama: List[psutil.Process] = []
        self._peak_ollama = 0.0
        self._peak_backend = 0.0
        self._peak_total = 0.0
        self._cpu0_ollama = 0.0
        self._cpu0_backend = 0.0
        self._vram0 = None
        self._peak_vram = None
        self.result = ResourceSample()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._sample()
            time.sleep(_SAMPLE_S)

    def _sample(self) -> None:
        o = _rss_mb(self._ollama)
        b = _rss_mb([self._backend])
        self._peak_ollama = max(self._peak_ollama, o)
        self._peak_backend = max(self._peak_backend, b)
        self._peak_total = max(self._peak_total, o + b)
        v = _vram_mb()
        if v is not None:
            self._peak_vram = v if self._peak_vram is None else max(self._peak_vram, v)

    def __enter__(self) -> "ResourceMonitor":
        if not self.local_ollama:
            self.result.notes.append("Ollama is remote; model RAM, VRAM and CPU measurements are unavailable.")
            return self
        self._ollama = _ollama_processes()
        self._cpu0_ollama = _cpu_seconds(self._ollama)
        self._cpu0_backend = _cpu_seconds([self._backend])
        self._vram0 = _vram_mb()
        self._sample()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        if not self.local_ollama:
            return
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=0.5)
        self._sample()
        # Runner processes may be spawned during the section (model load); include them.
        current = _ollama_processes()
        known = {p.pid for p in self._ollama}
        new_procs = [p for p in current if p.pid not in known]
        ollama_cpu = max(0.0, _cpu_seconds(self._ollama) - self._cpu0_ollama) + _cpu_seconds(new_procs)
        backend_cpu = max(0.0, _cpu_seconds([self._backend]) - self._cpu0_backend)
        r = self.result
        r.ollama_processes = len(current)
        r.peak_ollama_rss_mb = round(self._peak_ollama, 1) if self._ollama else None
        r.peak_backend_rss_mb = round(self._peak_backend, 1)
        r.peak_ram_mb = round(self._peak_total, 1)
        r.ollama_cpu_seconds = round(ollama_cpu, 3) if (self._ollama or new_procs) else None
        r.backend_cpu_seconds = round(backend_cpu, 3)
        r.cpu_seconds = round(ollama_cpu + backend_cpu, 3)
        r.peak_vram_mb = round(self._peak_vram, 1) if self._peak_vram is not None else None
        r.baseline_vram_mb = round(self._vram0, 1) if self._vram0 is not None else None
        if not current:
            r.notes.append("No Ollama process found; peak RAM covers the backend process only.")
        if new_procs:
            r.notes.append(f"{len(new_procs)} Ollama process(es) started during the section; their RSS "
                           "before the first sample may be missed.")
