import { LogEntry } from '../types/routing';

const q = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;

export function exportLogsToCSV(logs: LogEntry[], filename = 'router_telemetry_logs.csv'): void {
  const headers = ['id', 'timestamp', 'query', 'decision', 'selected_model', 'model_used', 'escalated', 'rag_source',
    'complexity_score', 'threshold', 'total_ms', 'routing_ms', 'peak_ram_mb', 'cpu_seconds', 'tokens_per_sec',
    'status', 'stop_reason', 'guardrail', 'baseline', 'reason'];
  const rows = logs.map((l: any) => [l.id, l.timestamp, l.query, l.decision, l.selectedModel, l.modelUsed, l.escalated,
    l.ragSource, l.complexityScore, l.thresholdUsed, l.totalMs ?? l.latencyMs, l.routingMs, l.peakRamMB ?? l.memoryMB,
    l.cpuTimeS, l.tokensPerSec, l.status, l.stopReason, l.guardrailTriggered, l.baseline, l.reason].map(q));
  const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
