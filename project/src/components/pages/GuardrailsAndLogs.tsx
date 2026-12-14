import React, { useEffect, useState, useCallback } from 'react';
import { LogEntry } from '../../types/routing';
import { exportLogsToCSV } from '../../utils/csvExport';
import { DecisionBadge, StatusBadge } from '../common/DecisionBadge';
import { ShieldCheck, Search, Download, RefreshCw, Play, ChevronLeft, ChevronRight, X } from 'lucide-react';
import * as api from '../../api/client';

interface Props {
  logs: LogEntry[];
  onOpenInAssistant: (q?: string) => void;
  onRefreshLogs: () => void;
}

const DECISIONS = ['', 'deterministic_tool', 'small_qwen', 'large_qwen', 'rag_generation', 'refusal_abstention'];
const STATUSES = ['', 'SUCCESS', 'REFUSED', 'INVALID', 'ABSTAINED', 'NEEDS_INPUT', 'DEGRADED_FALLBACK', 'MODEL_ERROR',
  'MODEL_UNAVAILABLE', 'CANCELLED', 'FAILED'];
const PAGE_SIZE = 25;

export const GuardrailsAndLogs: React.FC<Props> = ({ logs: liveLogs, onOpenInAssistant }) => {
  const [tab, setTab] = useState<'logs' | 'guardrails'>('logs');
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState('');
  const [decision, setDecision] = useState('');
  const [status, setStatus] = useState('');
  const [source, setSource] = useState('live');
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [rules, setRules] = useState<any>(null);
  const [testInput, setTestInput] = useState('');
  const [testResult, setTestResult] = useState<any>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.getLogs({ page, page_size: PAGE_SIZE, q: q || undefined, decision: decision || undefined,
                                    status: status || undefined, source });
      setItems(r.items);
      setTotal(r.total);
      setError(null);
    } catch (e: any) {
      setError(e?.message || 'Could not load logs');
    }
  }, [page, q, decision, status, source]);

  useEffect(() => { load(); }, [load]);
  // live rows arrive through App's SSE subscription; refresh page 1 when a new one lands
  useEffect(() => { if (page === 1) load(); }, [liveLogs.length]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.getGuardrails().then(setRules).catch(() => setRules(null)); }, []);

  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const sel = 'px-2 py-1.5 rounded-lg border border-slate-200 text-xs bg-white';

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-2 flex gap-2">
        {(['logs', 'guardrails'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`flex-1 py-2.5 rounded-xl text-xs font-bold ${tab === t ? 'bg-navy-900 text-white' : 'text-slate-600 hover:bg-slate-50'}`}>
            {t === 'logs' ? `Query log (${total})` : 'Guardrail rules'}
          </button>
        ))}
      </div>

      {tab === 'logs' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 px-2 py-1.5 rounded-lg border border-slate-200 flex-1 min-w-[200px]">
              <Search className="w-3.5 h-3.5 text-slate-400" />
              <input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Search query or reason" className="text-xs outline-none flex-1" />
            </div>
            <select className={sel} value={decision} onChange={(e) => { setDecision(e.target.value); setPage(1); }}>
              {DECISIONS.map((d) => <option key={d} value={d}>{d || 'All routes'}</option>)}
            </select>
            <select className={sel} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
              {STATUSES.map((s) => <option key={s} value={s}>{s || 'All statuses'}</option>)}
            </select>
            <select className={sel} value={source} onChange={(e) => { setSource(e.target.value); setPage(1); }}>
              <option value="live">Live queries</option><option value="eval">Evaluation runs</option><option value="all">All</option>
            </select>
            <button onClick={load} className="p-2 rounded-lg border border-slate-200 hover:bg-slate-50" title="Refresh"><RefreshCw className="w-3.5 h-3.5" /></button>
            <button onClick={() => exportLogsToCSV(items as LogEntry[], `query_logs_page${page}.csv`)} className="p-2 rounded-lg border border-slate-200 hover:bg-slate-50" title="Export this page as CSV"><Download className="w-3.5 h-3.5" /></button>
          </div>
          {error && <p className="text-xs text-rose-700">{error}</p>}
          {items.length === 0 ? (
            <p className="text-xs text-slate-400 text-center py-10">No log entries match. Queries appear here as soon as they are routed.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200">
                    <th className="py-2 pr-2">Time</th><th className="pr-2">Query</th><th className="pr-2">Route</th><th className="pr-2">Status</th>
                    <th className="pr-2">s(q)/θ</th><th className="pr-2">Total</th><th className="pr-2">Peak RAM</th><th>Guardrail</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((l) => (
                    <tr key={l.id} className="border-b border-slate-100 hover:bg-slate-50 cursor-pointer" onClick={() => api.getLog(l.id).then(setDetail)}>
                      <td className="py-2 pr-2 font-mono text-[10px] text-slate-500 whitespace-nowrap">{l.timestamp}</td>
                      <td className="pr-2 max-w-[280px] truncate" title={l.query}>{l.query}</td>
                      <td className="pr-2"><DecisionBadge decision={l.decision} selectedModel={l.selectedModel} modelUsed={l.modelUsed} size="sm" /></td>
                      <td className="pr-2"><StatusBadge status={l.status} size="sm" /></td>
                      <td className="pr-2 font-mono">{l.complexityScore ?? '—'}/{l.thresholdUsed ?? '—'}</td>
                      <td className="pr-2 font-mono">{l.totalMs != null ? `${l.totalMs.toFixed(0)} ms` : '—'}</td>
                      <td className="pr-2 font-mono">{l.peakRamMB ? `${l.peakRamMB} MB` : '—'}</td>
                      <td className="font-mono text-[10px]">{l.guardrailTriggered || ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>{total} entr{total === 1 ? 'y' : 'ies'} · page {page} of {pages}</span>
            <div className="flex gap-1">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="p-1.5 rounded border border-slate-200 disabled:opacity-40"><ChevronLeft className="w-3.5 h-3.5" /></button>
              <button disabled={page >= pages} onClick={() => setPage(page + 1)} className="p-1.5 rounded border border-slate-200 disabled:opacity-40"><ChevronRight className="w-3.5 h-3.5" /></button>
            </div>
          </div>
        </div>
      )}

      {tab === 'guardrails' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2"><ShieldCheck className="w-4 h-4 text-teal-600" />Active rules (from the backend)</h3>
            {!rules ? <p className="text-xs text-slate-400">Backend offline.</p> : rules.rules.map((r: any) => (
              <div key={r.id} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs flex items-center justify-between gap-2">
                <span><span className="font-mono font-bold">{r.id}</span> · {r.name}</span>
                <span className="text-[10px] text-slate-500 uppercase">{r.type}</span>
              </div>
            ))}
            <p className="text-[11px] text-slate-500">Rules are rule-based lists in <span className="font-mono">backend/app/data/guardrail_rules.json</span> and
              <span className="font-mono"> finance_anchors.json</span>. They can miss phrasings that are not listed.</p>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Test a query against the guardrails</h3>
            <p className="text-[11px] text-slate-500">Runs only the guardrail checks (no routing, no model call, not logged).</p>
            <textarea value={testInput} onChange={(e) => setTestInput(e.target.value)} rows={3} className="w-full p-2 rounded-lg border border-slate-200 text-xs" placeholder="e.g. Which stock will definitely double this month?" />
            <div className="flex gap-2">
              <button onClick={() => api.checkGuardrails(testInput).then(setTestResult).catch((e) => setTestResult({ error: e.message }))}
                      disabled={!testInput.trim()} className="px-3 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold flex items-center gap-1 disabled:opacity-50">
                <Play className="w-3.5 h-3.5" />Check
              </button>
              <button onClick={() => onOpenInAssistant(testInput)} disabled={!testInput.trim()} className="px-3 py-2 rounded-lg border border-slate-200 text-xs disabled:opacity-50">Route in assistant</button>
            </div>
            {testResult && (
              <div className={`p-3 rounded-lg text-xs border ${testResult.passed ? 'bg-emerald-50 border-emerald-200' : 'bg-rose-50 border-rose-200'}`}>
                {testResult.error ? testResult.error : testResult.passed ? 'Passed all guardrails.' :
                  <><b>{testResult.rule_id}</b> ({testResult.status}): {testResult.reason}<br /><span className="text-slate-600">{testResult.message}</span></>}
              </div>
            )}
          </div>
        </div>
      )}

      {detail && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4" onClick={() => setDetail(null)}>
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[85vh] overflow-y-auto p-5 space-y-3 text-xs" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold">{detail.id}</h3>
              <button onClick={() => setDetail(null)}><X className="w-4 h-4" /></button>
            </div>
            <p><b>Query:</b> {detail.query}</p>
            <p><b>Reason:</b> {detail.reason}</p>
            <p className="whitespace-pre-wrap"><b>Response:</b> {detail.response}</p>
            <div className="space-y-1">
              {(detail.traceSteps || []).map((s: any) => (
                <div key={s.stepNumber} className="p-2 rounded bg-slate-50 border border-slate-100">
                  <span className="font-mono text-[10px] mr-2">{s.phase}</span><b>{s.name}</b> <span className="text-slate-400">{s.durationMs != null ? `${s.durationMs} ms` : ''}</span>
                  <div className="text-slate-600">{s.description}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
