import React from 'react';
import { StatCard } from '../common/StatCard';
import { LogEntry } from '../../types/routing';
import { Zap, Cpu, Sparkles, Database, Wrench, ShieldAlert, Clock, ArrowUpRight, Info } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';

interface OverviewDashboardProps {
  logs: LogEntry[];
  stats?: any;
  backendOnline: boolean;
  onNavigateToAssistant: (exampleQuery?: string) => void;
  onNavigateToLogs: () => void;
}

const fmt = (v: number | null | undefined, unit: string) => (v === null || v === undefined ? '—' : `${v} ${unit}`);
const pct = (n: number, total: number) => (total ? `${((100 * n) / total).toFixed(1)}%` : '—');

const ROUTES: [string, string][] = [
  ['deterministic_tool', 'Tool'], ['small_qwen', 'Small Qwen'], ['large_qwen', 'Large Qwen'],
  ['rag_generation', 'RAG'], ['refusal_abstention', 'Refusal/abstain'],
];

export const OverviewDashboard: React.FC<OverviewDashboardProps> = ({ stats, backendOnline, onNavigateToAssistant, onNavigateToLogs }) => {
  if (!backendOnline) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-600">
        The backend is offline, so no statistics can be shown. Start the FastAPI server and refresh.
      </div>
    );
  }
  if (!stats || stats.empty || !stats.total_queries) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center space-y-3">
        <Zap className="w-10 h-10 text-slate-300 mx-auto" />
        <p className="text-sm font-semibold text-slate-800">No queries logged yet</p>
        <p className="text-xs text-slate-500 max-w-md mx-auto">
          This dashboard shows only measured values from the telemetry database ({stats?.database || 'unknown'}).
          Run a query in the assistant to see real routing statistics here.
        </p>
        <button onClick={() => onNavigateToAssistant()} className="px-4 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold">
          Open the assistant
        </button>
      </div>
    );
  }
  const n = stats.total_queries as number;
  const dc = stats.decision_counts || {};
  const chart = ROUTES.map(([k, label]) => ({ route: label, queries: dc[k] || 0, medianMs: stats.median_total_ms_by_decision?.[k] ?? null }));

  return (
    <div className="space-y-6">
      {stats.database !== 'mysql' && (
        <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
          Telemetry is stored in the local SQLite fallback because MySQL is not connected.
        </div>
      )}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Logged queries" value={n} icon={Zap} accentColor="slate" badge="measured" subtitle={`database: ${stats.database}`} />
        <StatCard title="Large-model calls" value={stats.large_model_calls} icon={Sparkles} accentColor="amber"
                  badge={pct(stats.large_model_calls, n)} subtitle={`${stats.escalations} escalation(s) from Small Qwen`} />
        <StatCard title="Median total latency" value={fmt(stats.median_total_ms, 'ms')} icon={Clock} accentColor="teal"
                  badge="wall clock" subtitle={`median routing overhead ${fmt(stats.median_routing_ms, 'ms')}`} />
        <StatCard title="CPU seconds (total)" value={stats.total_cpu_seconds} icon={Cpu} accentColor="blue"
                  badge="resource proxy" subtitle="not an energy measurement" />
        <StatCard title="Deterministic tools" value={dc.deterministic_tool || 0} icon={Wrench} accentColor="emerald" badge={pct(dc.deterministic_tool || 0, n)} />
        <StatCard title="Retrieval + Qwen" value={dc.rag_generation || 0} icon={Database} accentColor="blue" badge={pct(dc.rag_generation || 0, n)} />
        <StatCard title="Refusals" value={stats.refusals} icon={ShieldAlert} accentColor="rose" subtitle={`${stats.abstentions} abstention(s)`} />
        <StatCard title="Failures" value={stats.failures} icon={Info} accentColor="slate" subtitle="FAILED or MODEL_ERROR" />
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-slate-900">Queries by route (measured)</h3>
          <button onClick={onNavigateToLogs} className="text-xs text-teal-700 font-semibold flex items-center gap-1">
            Open logs <ArrowUpRight className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="route" tick={{ fontSize: 11 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="queries" fill="#0d9488" />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <table className="w-full text-xs">
          <thead><tr className="text-left text-slate-500"><th className="py-1">Route</th><th>Queries</th><th>Share</th><th>Median total latency</th></tr></thead>
          <tbody>
            {chart.map((r, i) => (
              <tr key={r.route} className="border-t border-slate-100">
                <td className="py-1.5 font-semibold">{r.route}</td><td>{r.queries}</td><td>{pct(r.queries, n)}</td>
                <td className="font-mono">{fmt(chart[i].medianMs, 'ms')}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-[11px] text-slate-400">
          Live queries only (evaluation runs are reported on the Benchmarks page). Medians include model loading when a model was cold.
          Median generation {fmt(stats.median_generation_ms, 'ms')}, median peak RAM {fmt(stats.median_peak_ram_mb, 'MB')},
          median {fmt(stats.median_tokens_per_sec, 'tokens/s')}.
        </p>
      </div>
    </div>
  );
};
