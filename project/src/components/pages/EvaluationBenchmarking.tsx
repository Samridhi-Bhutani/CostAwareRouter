import React, { useEffect, useState, useCallback } from 'react';
import { BarChart3, Play, AlertTriangle, Info } from 'lucide-react';
import * as api from '../../api/client';

const BASELINES = ['fixed_small', 'fixed_large', 'threshold', 'tools_rag_rules', 'full'];
const LABEL: Record<string, string> = {
  fixed_small: 'Fixed Small Qwen', fixed_large: 'Fixed Large Qwen', threshold: 'Threshold-based',
  tools_rag_rules: 'Tools + RAG (rules)', full: 'Full router',
};
const ROUTES = ['deterministic_tool', 'small_qwen', 'large_qwen', 'rag_generation', 'refusal_abstention'];
const v = (x: any, unit = '') => (x === null || x === undefined ? '—' : `${x}${unit}`);

export const EvaluationBenchmarking: React.FC = () => {
  const [runs, setRuns] = useState<any[]>([]);
  const [running, setRunning] = useState<any[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [form, setForm] = useState({ dataset: 'dev', repeats: 3, routing_only: false, baselines: [...BASELINES] });
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.getEvalResults();
      setRuns(r.runs);
      setRunning(r.running);
      if (!selected && r.runs.length) setSelected(r.runs.find((x) => x.status === 'COMPLETED')?.run_id || null);
    } catch (e: any) { setErr(`Backend unavailable: ${e?.message}`); }
  }, [selected]);

  useEffect(() => { load(); api.getEvalDatasets().then((d) => setDatasets(d.datasets)).catch(() => {}); }, [load]);
  useEffect(() => {
    if (!running.length) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [running.length, load]);

  const start = async () => {
    setErr(null);
    try { await api.startEval(form); load(); } catch (e: any) { setErr(e?.message); }
  };

  const run = runs.find((r) => r.run_id === selected);
  const res = run?.results;
  const measured = res && res.mode === 'full';

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3">
        <h3 className="text-sm font-bold flex items-center gap-2"><Play className="w-4 h-4 text-teal-600" />Run an evaluation</h3>
        <div className="flex flex-wrap gap-3 items-end text-xs">
          <label>Dataset<br />
            <select className="px-2 py-1.5 rounded border border-slate-200" value={form.dataset} onChange={(e) => setForm({ ...form, dataset: e.target.value })}>
              {datasets.map((d) => <option key={d.name} value={d.name} disabled={!d.items}>{d.name} ({d.items})</option>)}
            </select>
          </label>
          <label>Repeats<br />
            <input type="number" min={1} max={5} value={form.repeats} onChange={(e) => setForm({ ...form, repeats: Number(e.target.value) })} className="w-16 px-2 py-1.5 rounded border border-slate-200" />
          </label>
          <div className="flex flex-wrap gap-2">
            {BASELINES.map((b) => (
              <label key={b} className="flex items-center gap-1">
                <input type="checkbox" checked={form.baselines.includes(b)}
                       onChange={(e) => setForm({ ...form, baselines: e.target.checked ? [...form.baselines, b] : form.baselines.filter((x) => x !== b) })} />{LABEL[b]}
              </label>
            ))}
          </div>
          <label className="flex items-center gap-1" title="Routing decisions only; no model is called and no quality/latency is measured">
            <input type="checkbox" checked={form.routing_only} onChange={(e) => setForm({ ...form, routing_only: e.target.checked })} />routing only
          </label>
          <button onClick={start} disabled={!form.baselines.length || running.length > 0} className="px-3 py-2 rounded-lg bg-teal-600 text-white font-semibold disabled:opacity-50">Start</button>
        </div>
        <p className="text-[11px] text-slate-500">{datasets.find((d) => d.name === form.dataset)?.note}
          {' '}Full runs need Ollama with both models installed; the runner warms each model up first and refuses to start otherwise.</p>
        {running.map((j) => (
          <div key={j.run_id} className="text-xs p-2 rounded bg-teal-50 border border-teal-200">Running {j.run_id}: {j.done}/{j.total} queries</div>
        ))}
        {err && <div className="text-xs p-2 rounded bg-rose-50 border border-rose-200 text-rose-900 flex gap-2"><AlertTriangle className="w-4 h-4" />{err}</div>}
      </div>

      {runs.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center space-y-2">
          <BarChart3 className="w-10 h-10 text-slate-300 mx-auto" />
          <p className="text-sm font-semibold text-slate-800">No measured results yet</p>
          <p className="text-xs text-slate-500">Experimental validation is pending until benchmark runs are completed. Results appear here only after a run finishes.</p>
        </div>
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 space-y-4">
          <div className="flex flex-wrap gap-2 items-center text-xs">
            <span className="font-semibold">Run:</span>
            <select className="px-2 py-1.5 rounded border border-slate-200" value={selected || ''} onChange={(e) => setSelected(e.target.value)}>
              {runs.map((r) => <option key={r.run_id} value={r.run_id}>{r.run_id} · {r.split} · {r.mode} · {r.status}</option>)}
            </select>
          </div>
          {run && run.status !== 'COMPLETED' && <p className="text-xs text-slate-600">Status {run.status}. {run.error}</p>}
          {res && (
            <>
              <div className={`p-3 rounded-lg text-xs border ${measured ? 'bg-emerald-50 border-emerald-200' : 'bg-amber-50 border-amber-200'}`}>
                <Info className="inline w-3.5 h-3.5 mr-1" />
                {measured ? `Measured run: ${res.queries} queries × ${res.repeats} repeats on ${res.dataset_file}. ${res.dataset_note}`
                  : `Routing-only run (no model calls): only routing and refusal metrics are meaningful. ${res.dataset_note}`}
              </div>
              <p className="text-[11px] text-slate-500">{res.fairness_note}</p>

              <h4 className="text-xs font-bold text-slate-700">Quality</h4>
              <div className="overflow-x-auto"><table className="w-full text-xs">
                <thead><tr className="text-left text-slate-500 border-b"><th className="py-1">Baseline</th><th>Routing acc.</th><th>Numerical correctness</th><th>Evidence support</th><th>Refusal P / R</th><th>Answer F1 (proxy)</th></tr></thead>
                <tbody>{Object.entries(res.results).map(([b, m]: any) => (
                  <tr key={b} className="border-b border-slate-100"><td className="py-1.5 font-semibold">{LABEL[b] || b}</td>
                    <td>{v(m.routing_accuracy_pct, '%')}</td><td>{measured ? `${v(m.numerical_correctness_pct, '%')} (n=${m.numerical_items ?? 0})` : '—'}</td>
                    <td>{measured ? `${v(m.evidence_support_pct, '%')} (n=${m.evidence_items ?? 0})` : '—'}</td>
                    <td>{v(m.refusal_precision_pct, '%')} / {v(m.refusal_recall_pct, '%')}</td><td>{measured ? v(m.answer_token_f1_mean) : '—'}</td></tr>
                ))}</tbody></table></div>

              {measured && (<>
                <h4 className="text-xs font-bold text-slate-700">Efficiency and system behaviour</h4>
                <div className="overflow-x-auto"><table className="w-full text-xs">
                  <thead><tr className="text-left text-slate-500 border-b"><th className="py-1">Baseline</th><th>Median latency</th><th>p95</th><th>Median peak RAM</th><th>Median peak VRAM</th><th>CPU s (total)</th><th>Tokens/s</th><th>Unnecessary large calls</th><th>Routing overhead</th><th>Failure rate</th><th>Valid</th></tr></thead>
                  <tbody>{Object.entries(res.results).map(([b, m]: any) => (
                    <tr key={b} className="border-b border-slate-100"><td className="py-1.5 font-semibold">{LABEL[b] || b}</td>
                      <td>{v(m.median_latency_ms, ' ms')}</td><td>{v(m.p95_latency_ms, ' ms')}</td><td>{v(m.median_peak_ram_mb, ' MB')}</td><td>{v(m.median_peak_vram_mb, ' MB')}</td>
                      <td>{v(m.total_cpu_seconds)}</td><td>{v(m.median_tokens_per_sec)}</td><td>{v(m.unnecessary_large_model_calls)} ({v(m.unnecessary_large_model_calls_pct, '%')})</td>
                      <td>{v(m.routing_overhead_ms_median, ' ms')}</td><td>{v(m.failure_rate_pct, '%')}</td>
                      <td title={m.valid_for_comparison ? '' : 'Contains DEGRADED_FALLBACK runs'}>{m.valid_for_comparison ? 'yes' : 'no'}</td></tr>
                  ))}</tbody></table></div>
                <p className="text-[11px] text-slate-500">
                  {res.environment?.resource_metrics_scope === 'remote_unavailable'
                    ? 'Ollama ran on another machine. RAM, GPU memory and CPU time are unavailable for this run.'
                    : 'With local Ollama, peak RAM covers Ollama and the backend, and peak GPU memory covers the whole device. Older runs may show backend-machine readings for remote Ollama.'}
                </p>
              </>)}

              <h4 className="text-xs font-bold text-slate-700">Routing accuracy by expected outcome</h4>
              <div className="overflow-x-auto"><table className="w-full text-xs">
                <thead><tr className="text-left text-slate-500 border-b"><th className="py-1">Expected outcome</th>{Object.keys(res.results).map((b) => <th key={b}>{LABEL[b] || b}</th>)}</tr></thead>
                <tbody>{ROUTES.map((r) => (
                  <tr key={r} className="border-b border-slate-100"><td className="py-1.5 font-semibold">{r}</td>
                    {Object.values(res.results).map((m: any, i) => <td key={i}>{v(m.routing_accuracy_by_expected?.[r], '%')}</td>)}</tr>
                ))}</tbody></table></div>

              {res.environment && (
                <details className="text-[11px] text-slate-600"><summary className="cursor-pointer font-semibold">Environment recorded with this run</summary>
                  <pre className="whitespace-pre-wrap bg-slate-50 p-2 rounded border border-slate-200 mt-1">{JSON.stringify(res.environment, null, 2)}</pre>
                </details>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
};
