import React from 'react';
import { CheckCircle2, Circle, AlertTriangle } from 'lucide-react';
import type { Health } from '../../api/client';

interface Props { health: Health | null; backendOnline: boolean }

type Status = 'implemented' | 'implemented-needs-runtime' | 'planned';
const ITEMS: { layer: string; name: string; status: Status; detail: string }[] = [
  { layer: 'Frontend', name: 'React + TypeScript + Vite UI', status: 'implemented', detail: 'Calls the FastAPI backend through /api (Vite proxy to port 8000). DEMO mode is an explicit, labelled toggle.' },
  { layer: 'API', name: 'FastAPI backend (modular)', status: 'implemented', detail: 'backend/app: api, router, models, rag, financial, telemetry, evaluation, schemas.' },
  { layer: 'API', name: 'Server-Sent Events', status: 'implemented', detail: 'POST /api/route/stream (trace_step, token, result, error) and GET /api/logs/stream. Disconnect cancels generation.' },
  { layer: 'Router', name: 'Guardrails + finance-domain gate', status: 'implemented', detail: 'VAL-001, SAFE-501, SEC-701, MATH-301, DOC-404, DOM-102 (allow-list of finance anchors), AMB-201. Rule-based; can miss unlisted phrasings.' },
  { layer: 'Router', name: 'Feature-based complexity score and θ', status: 'implemented', detail: 'Single score on every path; weights and θ configurable; θ and similarity thresholds calibrated on the dev set.' },
  { layer: 'Router', name: 'Bounded loop: Plan → Act → Observe → Reassess → Stop', status: 'implemented', detail: 'At most 1 + MAX_RETRIES generation attempts; one Small→Large escalation on objective validation failure; otherwise abstain.' },
  { layer: 'Tools', name: 'Decimal EMI / simple / compound interest', status: 'implemented', detail: 'Explicit units, no default inputs, range validation, independent recomputation, unit tests with known values.' },
  { layer: 'Models', name: 'Small and Large Qwen via Ollama', status: 'implemented-needs-runtime', detail: 'Streaming, timeouts, cancellation, temperature/seed/keep-alive, warm-up; timings and tokens from Ollama metadata.' },
  { layer: 'RAG', name: 'ChromaDB + all-MiniLM-L6-v2', status: 'implemented', detail: 'Embedded persistent store; collections user_docs, rbi_kb, external_cache; cosine distance.' },
  { layer: 'RAG', name: 'PDF / CSV / XLSX / TXT ingestion', status: 'implemented', detail: 'Page numbers, sheet names, row groups with repeated headers, SHA-256 duplicate detection.' },
  { layer: 'RAG', name: 'Approved external official sources', status: 'implemented', detail: 'Allow-listed fetcher (rbi.org.in, dbie.rbi.org.in, finmin.gov.in, fbil.org.in) with disk cache and offline fallback.' },
  { layer: 'RAG', name: 'Evidence validation', status: 'implemented', detail: 'Citations must map to retrieved chunk IDs; numbers must appear (with units) in the cited chunks; conflicts and period coverage checked.' },
  { layer: 'Telemetry', name: 'MySQL telemetry (SQLAlchemy)', status: 'implemented-needs-runtime', detail: 'query_logs, trace_steps, documents, eval_runs, eval_items. Falls back to SQLite when MySQL is unavailable (shown in the header).' },
  { layer: 'Telemetry', name: 'Resource measurement (psutil)', status: 'implemented', detail: 'Peak RSS of the Ollama process tree + backend; CPU seconds as a proxy (not energy).' },
  { layer: 'Evaluation', name: 'Five baselines, repeats, warm-up, run IDs', status: 'implemented-needs-runtime', detail: 'Measured results require Ollama with both models; routing-only runs are labelled as such.' },
  { layer: 'Evaluation', name: 'Frozen test set with two independent annotators', status: 'planned', detail: 'local_documents/test_queries.json holds the queries; labels are added with scripts/merge_labels.py.' },
  { layer: 'Future work', name: 'Learned router, direct energy measurement', status: 'planned', detail: 'Not implemented in this study.' },
];

const icon = (s: Status) => s === 'implemented' ? <CheckCircle2 className="w-4 h-4 text-emerald-600" />
  : s === 'implemented-needs-runtime' ? <AlertTriangle className="w-4 h-4 text-amber-600" /> : <Circle className="w-4 h-4 text-slate-400" />;

export const ArchitecturePage: React.FC<Props> = ({ health, backendOnline }) => {
  const live = [
    ['Backend', backendOnline, backendOnline ? 'online' : 'offline'],
    ['Ollama', !!health?.ollama.connected, health?.ollama.connected ? `${health.ollama.installed.length} model(s); version ${health.ollama.version ?? '?'}` : (health?.ollama.error || 'not running')],
    ['Small model', !!health?.ollama.small_installed, health?.ollama.small_model || '—'],
    ['Large model', !!health?.ollama.large_installed, health?.ollama.large_model || '—'],
    ['Telemetry DB', !!health?.database.connected, health ? `${health.database.backend}${health.database.is_mysql ? '' : ' (MySQL not connected)'}` : '—'],
    ['ChromaDB', !!health?.chromadb.initialised, health ? Object.entries(health.chromadb.collections).map(([k, v]) => `${k}: ${v.count}`).join(', ') : '—'],
    ['Embedder', !!health?.embedder.is_real, health?.embedder.name || '—'],
  ] as const;
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-5">
        <h3 className="text-sm font-bold mb-3">Live component status (GET /api/health)</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
          {live.map(([k, ok, d]) => (
            <div key={k} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center gap-2">
              <span className={`w-2 h-2 rounded-full ${ok ? 'bg-emerald-500' : 'bg-rose-500'}`} /><b className="w-28">{k}</b><span className="text-slate-600 truncate">{d}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="bg-white rounded-2xl border border-slate-200 p-5">
        <h3 className="text-sm font-bold mb-1">Architecture</h3>
        <pre className="text-[11px] font-mono bg-slate-50 border border-slate-200 rounded-lg p-3 overflow-x-auto">{`React + Vite  ──/api (SSE)──▶  FastAPI
                               │
                               ▼
                 Input validation & guardrails ──▶ refuse
                               │
                               ▼
              Feature extraction · complexity s(q) · θ
                               │
        ┌──────────────┬───────┴────────┬─────────────────────────┐
        ▼              ▼                ▼                         ▼
  Deterministic   Small Qwen       Large Qwen        Retrieval: user docs → RBI KB → external
  tools (Decimal)  (Ollama)         (Ollama)          (ChromaDB, MiniLM)  ──▶ Small/Large Qwen
        │              │                │                         │
        └──────────────┴──── Output validation · escalate once · abstain ───┘
                               │
                               ▼
             Response + telemetry ──▶ MySQL (query_logs, trace_steps, eval_runs)`}</pre>
      </div>
      <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-2">
        <h3 className="text-sm font-bold">Implementation status</h3>
        <p className="text-[11px] text-slate-500">
          <CheckCircle2 className="inline w-3.5 h-3.5 text-emerald-600" /> implemented and tested ·
          <AlertTriangle className="inline w-3.5 h-3.5 text-amber-600 ml-2" /> implemented; needs Ollama/MySQL running to be exercised end to end ·
          <Circle className="inline w-3.5 h-3.5 text-slate-400 ml-2" /> planned
        </p>
        {ITEMS.map((it) => (
          <div key={it.name} className="p-2.5 rounded-lg border border-slate-100 bg-slate-50 text-xs flex gap-2">
            {icon(it.status)}
            <div><span className="text-[10px] uppercase text-slate-400 mr-2">{it.layer}</span><b>{it.name}</b>
              <div className="text-slate-600">{it.detail}</div></div>
          </div>
        ))}
      </div>
    </div>
  );
};
