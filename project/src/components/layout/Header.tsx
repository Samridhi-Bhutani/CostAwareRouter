import React from 'react';
import { PageId } from './Sidebar';
import { Server, Database, Boxes, FlaskConical } from 'lucide-react';
import type { Health } from '../../api/client';

interface HeaderProps {
  currentPage: PageId;
  health: Health | null;
  backendOnline: boolean;
  demoMode: boolean;
  onToggleDemo: () => void;
}

const PAGE_META: Record<PageId, { title: string; subtitle: string }> = {
  overview: { title: 'Overview Dashboard', subtitle: 'Measured routing telemetry from the backend database' },
  assistant: { title: 'Financial AI Assistant', subtitle: 'Live routing with streamed trace steps and local Qwen output' },
  routing_explanation: { title: 'Routing Architecture & Explanation', subtitle: 'How the router decides, with live dry-run decisions' },
  knowledge_base: { title: 'Finance Knowledge Base & RAG', subtitle: 'User documents, the RBI knowledge base and approved external sources' },
  deterministic_tools: { title: 'Deterministic Financial Tools', subtitle: 'Decimal EMI, simple-interest and compound-interest calculators' },
  guardrails_logs: { title: 'Guardrails & Telemetry Logs', subtitle: 'Guardrail rules and the persistent query log' },
  evaluation_benchmarks: { title: 'Evaluation & Benchmarking', subtitle: 'Measured results of the five baselines' },
  architecture: { title: 'Architecture & Implementation Status', subtitle: 'What is implemented, what is planned, and live component status' },
};

const Dot = ({ ok, warn }: { ok: boolean; warn?: boolean }) => (
  <span className={`w-1.5 h-1.5 rounded-full ${ok ? (warn ? 'bg-amber-500' : 'bg-emerald-500') : 'bg-rose-500'}`} />
);

export const Header: React.FC<HeaderProps> = ({ currentPage, health, backendOnline, demoMode, onToggleDemo }) => {
  const meta = PAGE_META[currentPage] || PAGE_META.overview;
  const o = health?.ollama;
  const db = health?.database;
  const ch = health?.chromadb;
  const ollamaLabel = !o ? 'unknown' : !o.connected ? 'Not running'
    : `${o.small_installed ? o.small_model : `${o.small_model} missing`} · ${o.large_installed ? o.large_model : `${o.large_model} missing`}`;
  const dbLabel = !db ? 'unknown' : !db.connected ? 'Unavailable' : db.is_mysql ? 'MySQL' : 'SQLite fallback';
  const kbCount = ch?.collections?.rbi_kb?.count;

  return (
    <header className="bg-white border-b border-slate-200 px-8 py-4 sticky top-0 z-30 shadow-xs">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">{meta.title}</h2>
          <p className="text-xs text-slate-500 mt-0.5">{meta.subtitle}</p>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <div className="flex items-center gap-2 bg-slate-50 border border-slate-200 px-3 py-1.5 rounded-xl text-xs flex-wrap">
            <div className="flex items-center gap-1.5 font-semibold" title="FastAPI backend">
              <Dot ok={backendOnline} />
              <span className={backendOnline ? 'text-slate-700' : 'text-rose-600'}>{backendOnline ? 'Backend online' : 'Backend offline'}</span>
            </div>
            <span className="text-slate-300">|</span>
            <div className="flex items-center gap-1.5 text-slate-600" title={o?.error || o?.setup_hint || 'Ollama'}>
              <Server className="w-3.5 h-3.5" />
              <span className="font-mono">{ollamaLabel}</span>
              <Dot ok={!!o?.connected && !!o?.small_installed} warn={!!o?.connected && !o?.large_installed} />
            </div>
            <span className="text-slate-300">|</span>
            <div className="flex items-center gap-1.5 text-slate-600" title={db?.warning || db?.error || ''}>
              <Database className="w-3.5 h-3.5" />
              <span className="font-mono">{dbLabel}</span>
              <Dot ok={!!db?.connected} warn={!!db?.connected && !db?.is_mysql} />
            </div>
            <span className="text-slate-300">|</span>
            <div className="flex items-center gap-1.5 text-slate-600"
                 title={`${health?.embedder?.name || ''} ${health?.embedder?.warning || ''}`}>
              <Boxes className="w-3.5 h-3.5" />
              <span className="font-mono">ChromaDB {kbCount !== undefined ? `${kbCount} RBI chunks` : ''}</span>
              <Dot ok={!!ch?.initialised} warn={!!ch?.initialised && !health?.embedder?.is_real} />
            </div>
          </div>
          <button
            onClick={onToggleDemo}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border ${
              demoMode ? 'bg-amber-100 border-amber-300 text-amber-900' : 'bg-white border-slate-200 text-slate-500 hover:bg-slate-50'}`}
            title="DEMO mode uses the offline simulator with illustrative data. Nothing is sent to or stored by the backend."
          >
            <FlaskConical className="w-3.5 h-3.5" />
            {demoMode ? 'DEMO mode ON' : 'Demo mode off'}
          </button>
        </div>
      </div>
      {demoMode && (
        <div className="mt-3 text-xs bg-amber-50 border border-amber-300 text-amber-900 rounded-lg px-3 py-2">
          DEMO MODE: responses come from the in-browser simulator with illustrative text and numbers. They are not
          measured, not produced by Qwen, and are never logged. Turn demo mode off to use the real backend.
        </div>
      )}
      {!demoMode && health && health.startup?.phase !== 'ready' && (
        <div className="mt-3 text-xs bg-slate-50 border border-slate-200 text-slate-700 rounded-lg px-3 py-2">
          Backend starting: {health.startup?.phase}…
        </div>
      )}
    </header>
  );
};
