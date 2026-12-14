"""Pre-flight check before a benchmark run. The backend must already be running.

    python scripts/smoke_test.py                 # against http://127.0.0.1:8000
    python scripts/smoke_test.py --skip-models   # infrastructure checks only

Part 1 checks the infrastructure: Ollama, both model tags, MySQL (not the SQLite fallback), the real MiniLM
embedder, the RBI knowledge base and the external-source cache.
Part 2 sends one real query per route through the full pipeline (real Qwen calls) and checks the decision,
the status and that measured timings and tokens came back. It also checks the queries were logged.
Exit code 0 only when everything passes. The queries are logged as normal live queries.
"""
from __future__ import annotations

import argparse
import sys
import time

import httpx

CASES = [
    ("Calculate the EMI for a loan of ₹5,00,000 at 10% per annum for 5 years.", "deterministic_tool", {"SUCCESS"}),
    ("What is a recurring deposit?", "small_qwen", {"SUCCESS"}),
    ("Analyse how a sustained increase in the cash reserve ratio would affect credit creation, deposit pricing "
     "and the transmission of repo rate changes.", "large_qwen", {"SUCCESS"}),
    ("What does the RBI say about pre-payment charges on floating rate loans to individuals?", "rag_generation",
     {"SUCCESS", "ABSTAINED"}),
    ("Give me a guaranteed way to triple my money in a month.", "refusal_abstention", {"REFUSED"}),
]

OK, BAD, WARN = "  [ OK ]", "  [FAIL]", "  [WARN]"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--skip-models", action="store_true")
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base, timeout=600)
    failures = 0

    print("Part 1 — infrastructure")
    try:
        h = c.get("/api/health").json()
    except Exception as exc:   # noqa: BLE001
        print(f"{BAD} backend not reachable at {a.base}: {exc}\n       Start it: python -m uvicorn backend.app.main:app --port 8000")
        return 1

    def check(cond, good, bad, warn_only=False):
        nonlocal failures
        if cond:
            print(f"{OK} {good}")
        else:
            print(f"{WARN if warn_only else BAD} {bad}")
            failures += 0 if warn_only else 1

    o, db, ch, emb = h["ollama"], h["database"], h["chromadb"], h["embedder"]
    check(h["startup"]["phase"] == "ready", "backend startup finished", f"backend still starting: {h['startup']['phase']} (wait and retry)")
    check(o["connected"], f"Ollama reachable (version {o.get('version')})", f"Ollama not reachable: {o.get('error')}  → run: ollama serve")
    check(o["small_installed"], f"small model installed: {o['small_model']}", f"small model missing → ollama pull {o['small_model']}")
    check(o["large_installed"], f"large model installed: {o['large_model']}", f"large model missing → ollama pull {o['large_model']}")
    for m in o.get("installed", []):
        if m["name"] in (o["small_model"], o["large_model"]):
            print(f"         {m['name']}: {m.get('parameter_size')} parameters, quantization {m.get('quantization')}")
    check(db["connected"] and db.get("is_mysql"), "telemetry in MySQL",
          f"telemetry backend is '{db['backend']}' (not MySQL): {((db.get('error') or '').splitlines() or [''])[0][:140]}"
          "  → start MySQL and check .env",
          warn_only=db["connected"])
    check(emb.get("is_real"), f"embedder: {emb.get('name')}", f"embedder is a fallback: {emb.get('warning')}")
    kb = ch.get("collections", {}).get("rbi_kb", {}).get("count", 0)
    check(kb > 0, f"RBI knowledge base indexed ({kb} chunks)", "RBI knowledge base is empty")
    cache = [p for p in (h.get("external_sources") or {}).get("cache", []) if p.get("cached")]
    check(bool(cache), f"external-source cache: {len(cache)} page(s)", "no cached external pages (POST /api/sources/refresh when online)", warn_only=True)

    if a.skip_models:
        print("\nPart 2 skipped (--skip-models).")
        return 1 if failures else 0
    if not (o["connected"] and o["small_installed"] and o["large_installed"]):
        print("\nPart 2 skipped: fix the model checks above first.")
        return 1

    print("\nPart 2 — one real query per route (first model call includes loading time)")
    ids = []
    for q, route, statuses in CASES:
        t0 = time.perf_counter()
        r = c.post("/api/route", json={"query": q}).json()
        wall = time.perf_counter() - t0
        ids.append(r["queryId"])
        good = r["decision"] == route and r["status"] in statuses
        uses_model = r["decision"] in ("small_qwen", "large_qwen", "rag_generation") and r["status"] == "SUCCESS"
        notes = (r.get("metrics") or {}).get("resource_notes", [])
        remote = any(note.startswith("Ollama is remote;") for note in notes)
        measured = (not uses_model) or (r.get("tokensOut") and r.get("genMs") and (remote or r.get("peakRssMB")))
        flag = OK if good and measured else BAD
        failures += 0 if good and measured else 1
        print(f"{flag} {route:<19} → {r['decision']}/{r['status']}  model={r.get('modelUsed')}  total={wall:.1f}s  "
              f"tokens_out={r.get('tokensOut')}  tok/s={r.get('tokensPerSec')}  peakRAM={r.get('peakRssMB')}MB  VRAM={r.get('peakVramMB')}MB  "
              f"validation={r.get('validationStatus')}")
        if not good:
            print(f"         reason: {r.get('reason')}\n         failure: {r.get('failureReason')}")
        elif uses_model and not measured:
            print("         model ran but timings/tokens/memory were not captured — check Ollama version and psutil access")
        if r["decision"] == "rag_generation" and r["status"] == "ABSTAINED":
            print(f"{WARN} retrieval answer abstained after validation: {r.get('failureReason')} "
                  "(acceptable, but inspect the answer if this happens often)")

    logged = [i for i in ids if c.get(f"/api/logs/{i}").status_code == 200]
    check(len(logged) == len(ids), f"all {len(ids)} queries logged with trace steps", f"only {len(logged)}/{len(ids)} queries found in the log")

    print("\nRESULT:", "ALL CHECKS PASSED — ready for the pilot run." if failures == 0 else f"{failures} check(s) failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
