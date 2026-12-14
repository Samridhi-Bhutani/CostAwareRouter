// Typed client for the FastAPI backend. All requests go to /api, which Vite proxies to
// http://127.0.0.1:8000 in development (see vite.config.ts). No credentials live in the frontend.
import { RoutingResult, RoutingTraceStep } from '../types/routing';

const BASE = (import.meta as any).env?.VITE_API_BASE || '';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

// ---------------------------------------------------------------- health & config
export interface Health {
  backend: { status: string; demo_mode: boolean };
  ollama: {
    connected: boolean; error: string | null; version?: string | null;
    installed: { name: string; parameter_size?: string; quantization?: string }[];
    loaded: string[]; small_model: string; small_installed: boolean; large_model: string; large_installed: boolean;
    setup_hint: string | null;
  };
  database: { backend: string; connected: boolean; is_mysql: boolean; warning: string | null; error: string | null };
  chromadb: { initialised: boolean; mode: string; collections: Record<string, { count: number; embedding_model?: string }>; error: string | null };
  embedder: { name: string | null; is_real: boolean; warning?: string | null };
  knowledge_base: any;
  external_sources: any;
  startup: { phase: string };
}

export const getHealth = (signal?: AbortSignal) => request<Health>('/api/health', { signal });

export interface ConfigResponse {
  values: Record<string, any>;
  sources: Record<string, string>;
  mutable: string[];
  baselines: string[];
  ablations: string[];
  complexity_weights: Record<string, number>;
}
export const getConfig = (signal?: AbortSignal) => request<ConfigResponse>('/api/config', { signal });
export const putConfig = (changes: Record<string, any>) => request<ConfigResponse>('/api/config', json('PUT', changes));

// ---------------------------------------------------------------- routing (SSE)
export interface RouteOptions {
  attachedDocs?: string[];
  complexityThreshold?: number;
  dryRun?: boolean;
}

export interface StreamHandlers {
  onStep?: (step: RoutingTraceStep) => void;
  onToken?: (text: string, attempt: number, model: string) => void;
  signal?: AbortSignal;
}

function routeBody(query: string, o: RouteOptions) {
  return {
    query,
    attached_docs: o.attachedDocs ?? [],
    complexity_threshold: o.complexityThreshold ?? null,
    dry_run: o.dryRun ?? false,
  };
}

/** POST /api/route/stream and parse Server-Sent Events. Resolves with the final result. Aborting the signal
 *  closes the connection, which cancels generation on the server. */
export async function routeStream(query: string, o: RouteOptions, h: StreamHandlers = {}): Promise<RoutingResult> {
  const res = await fetch(`${BASE}/api/route/stream`, { ...json('POST', routeBody(query, o)), signal: h.signal });
  if (!res.ok || !res.body) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).detail ?? msg; } catch { /* ignore */ }
    throw new ApiError(res.status, msg);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let result: RoutingResult | null = null;
  let errorMsg: string | null = null;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx: number;
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      let event = 'message';
      const dataLines: string[] = [];
      for (const line of raw.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim();
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart());
      }
      if (!dataLines.length) continue;
      const data = JSON.parse(dataLines.join('\n'));
      if (event === 'trace_step') h.onStep?.(data);
      else if (event === 'token') h.onToken?.(data.text, data.attempt, data.model);
      else if (event === 'result') result = data;
      else if (event === 'error') errorMsg = data.message;
    }
  }
  if (result) return result;
  throw new ApiError(500, errorMsg || 'Stream ended without a result');
}

export const routeOnce = (query: string, o: RouteOptions = {}) =>
  request<RoutingResult>('/api/route', json('POST', routeBody(query, o)));

// ---------------------------------------------------------------- logs & stats
export interface LogQuery {
  page?: number; page_size?: number; decision?: string; status?: string; baseline?: string; source?: string; q?: string;
}
export interface LogPage { items: any[]; total: number; page: number; page_size: number }
export const getLogs = (p: LogQuery = {}) => {
  const qs = new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => [k, String(v)]));
  return request<LogPage>(`/api/logs?${qs}`);
};
export const getLog = (id: string) => request<any>(`/api/logs/${encodeURIComponent(id)}`);
export const getStats = (source = 'live') => request<any>(`/api/stats?source=${source}`);

/** Live log stream (SSE, GET). Returns a function that closes the stream. */
export function subscribeLogs(onLog: (row: any) => void): () => void {
  const es = new EventSource(`${BASE}/api/logs/stream`);
  es.addEventListener('log', (e) => onLog(JSON.parse((e as MessageEvent).data)));
  return () => es.close();
}

// ---------------------------------------------------------------- documents & retrieval
export interface DocumentRecord {
  id: string; name: string; title: string; type: string; collection: string; sourceType: string; sourceUrl?: string;
  publisher?: string; publicationDate?: string; uploadDate?: string; sizeKB: number; chunksCount: number;
  indexingStatus: string; error?: string | null;
}
export const listDocuments = (collection?: string) =>
  request<{ items: DocumentRecord[]; database?: 'unavailable' }>(`/api/documents${collection ? `?collection=${collection}` : ''}`);
export const documentChunks = (id: string, limit = 5) =>
  request<{ collection: string; chunks: { id: string; text: string; locator: string }[] }>(`/api/documents/${id}/chunks?limit=${limit}`);
export async function uploadDocument(file: File) {
  const fd = new FormData();
  fd.append('file', file);
  return request<{ status: string; doc_id: string; chunk_count: number; duplicate: boolean; sample_chunks?: string[] }>(
    '/api/documents', { method: 'POST', body: fd });
}
export const deleteDocument = (id: string) => request<any>(`/api/documents/${id}`, { method: 'DELETE' });
export const retrieve = (query: string, attachedDocs: string[] = [], includeExternal = false) =>
  request<any>('/api/retrieve', json('POST', { query, attached_docs: attachedDocs, include_external: includeExternal }));
export const getSources = () => request<any>('/api/sources');
export const refreshSources = () => request<any>('/api/sources/refresh', { method: 'POST' });

// ---------------------------------------------------------------- tools
export const toolEmi = (principal: string, rate: string, months: string) =>
  request<any>('/api/tools/emi', json('POST', { principal, annual_rate_pct: rate, tenure_months: months }));
export const toolSimpleInterest = (principal: string, rate: string, months: string) =>
  request<any>('/api/tools/simple-interest', json('POST', { principal, annual_rate_pct: rate, tenure_months: months }));
export const toolCompoundInterest = (principal: string, rate: string, months: string, periodsPerYear: number) =>
  request<any>('/api/tools/compound-interest',
    json('POST', { principal, annual_rate_pct: rate, tenure_months: months, periods_per_year: periodsPerYear }));

// ---------------------------------------------------------------- guardrails & evaluation
export const getGuardrails = () => request<any>('/api/guardrails');
export const checkGuardrails = (query: string) => request<any>('/api/guardrails/check', json('POST', { query }));
export const getEvalResults = () => request<{ runs: any[]; running: any[] }>('/api/eval/results');
export const getEvalDatasets = () => request<{ datasets: any[] }>('/api/eval/datasets');
export const startEval = (body: { baselines: string[]; dataset: string; repeats: number; routing_only: boolean; limit?: number }) =>
  request<{ run_id: string }>('/api/eval/run', json('POST', body));
export const getEvalStatus = (id: string) => request<any>(`/api/eval/status/${id}`);
