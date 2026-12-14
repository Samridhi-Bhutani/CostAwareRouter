import React, { useState, useRef, useEffect } from 'react';
import { RoutingResult, DocumentItem, RoutingTraceStep } from '../../types/routing';
import { PREDEFINED_EXAMPLE_QUERIES } from '../../data/mockQueries';
import { DecisionBadge, StatusBadge } from '../common/DecisionBadge';
import { Send, Paperclip, Sparkles, Cpu, Wrench, ShieldAlert, Database, FileText, Clock, HardDrive, Layers, Square, Gauge } from 'lucide-react';

export interface RunHandlers {
  onStep?: (s: RoutingTraceStep) => void;
  onToken?: (text: string, attempt: number, model: string) => void;
  signal?: AbortSignal;
}

interface FinancialAssistantProps {
  onRunQuery: (query: string, attachedDocs: DocumentItem[], handlers: RunHandlers) => Promise<RoutingResult>;
  userDocuments: DocumentItem[];
  onUploadDocument: (file: File) => Promise<string>;
  activeResult: RoutingResult | null;
  history: RoutingResult[];
  onSelectResult: (result: RoutingResult) => void;
  initialQuery?: string;
  onClearInitialQuery?: () => void;
  complexityThreshold?: number;
  onThresholdChange?: (val: number) => void;
  backendOnline: boolean;
  demoMode: boolean;
}

const REQUEST_TIMEOUT_MS = 300_000;

const fmtMs = (v?: number | null) => (v === null || v === undefined ? '—' : v >= 1000 ? `${(v / 1000).toFixed(2)} s` : `${v.toFixed(1)} ms`);

const PHASE_STYLE: Record<string, string> = {
  PLAN: 'bg-slate-200 text-slate-700', ACT: 'bg-teal-100 text-teal-800', OBSERVE: 'bg-blue-100 text-blue-800',
  REASSESS: 'bg-amber-100 text-amber-800', STOP: 'bg-navy-900 text-white',
};

const TraceList: React.FC<{ steps: RoutingTraceStep[] }> = ({ steps }) => (
  <div className="space-y-2">
    {steps.map((step) => (
      <div key={step.stepNumber} className="p-2.5 rounded-xl border border-slate-100 bg-slate-50 flex items-start gap-2.5 text-xs">
        <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold mt-0.5 shrink-0 ${PHASE_STYLE[step.phase || ''] || 'bg-slate-200'}`}>
          {step.phase || step.stepNumber}
        </span>
        <div className="flex-1 space-y-0.5 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className={`font-semibold ${step.status === 'failed' ? 'text-rose-700' : step.status === 'warning' ? 'text-amber-700' : 'text-slate-800'}`}>
              {step.name.replace(/^[A-Za-z]+: /, '')}
            </span>
            <span className="font-mono text-[10px] text-slate-400 shrink-0">
              {step.durationMs !== null && step.durationMs !== undefined ? `${step.durationMs} ms` : ''}
            </span>
          </div>
          <p className="text-[11px] text-slate-600 break-words">{step.description}</p>
        </div>
      </div>
    ))}
  </div>
);

export const FinancialAssistant: React.FC<FinancialAssistantProps> = ({
  onRunQuery, userDocuments, onUploadDocument, activeResult, history, onSelectResult, initialQuery = '',
  onClearInitialQuery, complexityThreshold, onThresholdChange, backendOnline, demoMode,
}) => {
  const [inputQuery, setInputQuery] = useState(initialQuery);
  const [pendingQuery, setPendingQuery] = useState('');
  const [selectedAttachedDocId, setSelectedAttachedDocId] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [liveSteps, setLiveSteps] = useState<RoutingTraceStep[]>([]);
  const [liveText, setLiveText] = useState('');
  const [liveModel, setLiveModel] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [showDocSelector, setShowDocSelector] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const scrollChatToBottom = () => {
    const chat = chatScrollRef.current;
    if (chat) chat.scrollTo({ top: chat.scrollHeight, behavior: 'smooth' });
  };
  const abortRef = useRef<AbortController | null>(null);
  const attemptRef = useRef(0);

  useEffect(() => {
    if (initialQuery) {
      setInputQuery(initialQuery);
      onClearInitialQuery?.();
    }
  }, [initialQuery, onClearInitialQuery]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const chronologicalHistory = [...history].reverse();
  const canSend = !!inputQuery.trim() && !isProcessing && (backendOnline || demoMode);

  const handleSend = async () => {
    if (!canSend) return;
    const q = inputQuery.trim();
    setInputQuery('');
    setPendingQuery(q);
    setIsProcessing(true);
    setLiveSteps([]);
    setLiveText('');
    setLiveModel('');
    setError(null);
    attemptRef.current = 0;
    const controller = new AbortController();
    abortRef.current = controller;
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    const attached = userDocuments.filter((d) => d.id === selectedAttachedDocId);
    setTimeout(scrollChatToBottom, 50);
    try {
      await onRunQuery(q, attached, {
        signal: controller.signal,
        onStep: (s) => setLiveSteps((prev) => [...prev, s]),
        onToken: (text, attempt, model) => {
          if (attempt !== attemptRef.current) {    // a new attempt (escalation/retry) starts a fresh answer
            attemptRef.current = attempt;
            setLiveText('');
          }
          setLiveModel(model);
          setLiveText((prev) => prev + text);
        },
      });
    } catch (err: any) {
      if (controller.signal.aborted) setError('Request cancelled (or timed out). The cancellation was logged by the backend.');
      else setError(err?.message || 'Request failed');
    } finally {
      clearTimeout(timer);
      abortRef.current = null;
      setIsProcessing(false);
      setPendingQuery('');
      setTimeout(scrollChatToBottom, 100);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadMsg(`Uploading and indexing ${file.name}…`);
    try {
      setUploadMsg(`${file.name}: ${await onUploadDocument(file)}`);
    } catch (err: any) {
      setUploadMsg(`${file.name}: upload failed — ${err?.message || err}`);
    }
    e.target.value = '';
  };

  const selectedAttachedDoc = userDocuments.find((d) => d.id === selectedAttachedDocId);

  const routeIcon = (d: string) => d === 'deterministic_tool' ? <Wrench className="w-4 h-4 text-emerald-600" />
    : d === 'small_qwen' ? <Cpu className="w-4 h-4 text-teal-600" />
    : d === 'large_qwen' ? <Sparkles className="w-4 h-4 text-amber-600" />
    : d === 'rag_generation' ? <Database className="w-4 h-4 text-blue-600" />
    : <ShieldAlert className="w-4 h-4 text-rose-600" />;

  const routeTitle = (r: RoutingResult) => r.decision === 'deterministic_tool' ? 'Deterministic calculation (Decimal)'
    : r.decision === 'rag_generation' ? `Grounded generation (${r.modelUsed || r.selectedModel})`
    : r.decision === 'refusal_abstention' ? 'Refusal / abstention'
    : `Local model: ${r.modelUsed || r.selectedModel}`;

  return (
    <div className="flex flex-col gap-6 lg:h-full">
      {!backendOnline && !demoMode && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-900">
          The backend is not reachable. Start it with <code className="font-mono">python -m uvicorn backend.app.main:app --port 8000</code>,
          or switch on DEMO mode (header) to use the illustrative offline simulator.
        </div>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-12 lg:grid-rows-[minmax(0,1fr)] lg:min-h-0 lg:flex-1 gap-6">
        <div className="lg:col-span-7 min-w-0 flex flex-col gap-4">
          <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs shrink-0">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                Example queries (one per route)
              </span>
              {complexityThreshold !== undefined && onThresholdChange && (
                <div className="flex items-center gap-2 bg-slate-50 border border-slate-200 px-2.5 py-1 rounded-lg text-xs"
                     title="Complexity threshold θ for this session: Small Qwen if s(q) < θ, Large Qwen otherwise">
                  <span className="text-[11px] font-medium text-slate-600">θ:</span>
                  <input type="range" min="0" max="100" value={complexityThreshold}
                         onChange={(e) => onThresholdChange(Number(e.target.value))}
                         className="w-20 accent-teal-600 h-1 bg-slate-200 rounded cursor-pointer" />
                  <span className="font-mono text-xs font-bold text-teal-700 w-6 text-right">{complexityThreshold}</span>
                </div>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {PREDEFINED_EXAMPLE_QUERIES.map((item) => (
                <button key={item.id} onClick={() => setInputQuery(item.query)}
                  className="text-left text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-teal-50 hover:border-teal-300 text-slate-700 transition-all font-medium flex items-center gap-1.5"
                  title={item.description}>
                  <span className="truncate max-w-[230px]">{item.query}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-xs flex flex-col h-[600px] lg:h-auto lg:min-h-0 lg:flex-1 overflow-hidden">
            <div ref={chatScrollRef} className="min-h-0 flex-1 p-5 overflow-y-auto overscroll-contain space-y-6 bg-slate-50/50">
              {chronologicalHistory.map((item, index) => {
                const isSelected = activeResult?.queryId === item.queryId;
                return (
                  <div key={item.queryId || index} onClick={() => onSelectResult(item)}
                       className={`space-y-3 cursor-pointer rounded-xl p-1 ${isSelected ? 'ring-2 ring-teal-500/30' : ''}`}>
                    <div className="flex justify-end">
                      <div className="max-w-[85%] bg-navy-900 text-white p-3.5 rounded-2xl rounded-tr-xs shadow-xs text-xs font-medium">
                        <p>{item.query}</p>
                      </div>
                    </div>
                    <div className="space-y-2">
                      <div className="flex items-center justify-between bg-slate-100/90 p-2.5 rounded-xl border border-slate-200 text-xs flex-wrap gap-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <DecisionBadge decision={item.decision} selectedModel={item.selectedModel} modelUsed={item.modelUsed}
                                         fallbackUsed={item.fallbackUsed} />
                          <StatusBadge status={item.status as any} size="sm" />
                          {item.escalated && <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">escalated</span>}
                          {item.isDemo && <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-200 text-amber-900 font-bold">DEMO</span>}
                        </div>
                        <div className="flex items-center gap-3 font-mono text-[11px] text-slate-500">
                          <span className="flex items-center gap-1" title="Measured wall-clock time"><Clock className="w-3 h-3" />{fmtMs(item.totalMs ?? item.estimatedLatencyMs)}</span>
                          {item.peakRssMB ? <span className="flex items-center gap-1" title="Peak RSS of Ollama + backend"><HardDrive className="w-3 h-3" />{item.peakRssMB} MB</span> : null}
                        </div>
                      </div>
                      <div className={`p-4 rounded-2xl border text-xs shadow-xs space-y-3 ${
                        item.decision === 'refusal_abstention' ? 'bg-rose-50/60 border-rose-200 text-rose-950'
                          : item.decision === 'deterministic_tool' ? 'bg-emerald-50/60 border-emerald-200' : 'bg-white border-slate-200'}`}>
                        <div className="flex items-center gap-2 pb-2 border-b border-slate-200/60">
                          {routeIcon(item.decision)}
                          <span className="font-bold text-xs">{routeTitle(item)}</span>
                        </div>
                        <div className="font-sans leading-relaxed whitespace-pre-wrap text-slate-800">{item.response}</div>

                        {item.calculationDetails && (
                          <div className="mt-3 p-3.5 rounded-xl bg-white border border-emerald-200 space-y-2">
                            <div className="flex items-center justify-between text-xs">
                              <span className="font-bold text-emerald-800">{item.calculationDetails.toolName}</span>
                              <span className="font-mono text-[10px] text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                                Decimal · recomputed
                              </span>
                            </div>
                            <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                              {Object.entries((item.calculationDetails as any).display || item.calculationDetails.outputs).map(([k, v]) => (
                                <div key={k} className="p-2 rounded-lg bg-emerald-50/50 border border-emerald-100">
                                  <span className="text-[10px] text-slate-500 uppercase font-semibold block">{k.replace(/_/g, ' ')}</span>
                                  <span className="text-sm font-bold text-slate-900 font-mono mt-0.5 block">{String(v)}</span>
                                </div>
                              ))}
                            </div>
                            <div className="text-[11px] font-mono text-slate-500 pt-1">Formula: {item.calculationDetails.formulaUsed}</div>
                            {(item.calculationDetails as any).substituted && (
                              <div className="text-[11px] font-mono text-slate-500">Substituted: {(item.calculationDetails as any).substituted}</div>
                            )}
                          </div>
                        )}

                        {item.retrievedChunks && item.retrievedChunks.length > 0 && (
                          <div className="mt-3 p-3 rounded-xl bg-blue-50/70 border border-blue-200 space-y-2">
                            <div className="flex items-center justify-between text-xs">
                              <span className="font-bold text-blue-900 flex items-center gap-1.5">
                                <FileText className="w-3.5 h-3.5 text-blue-700" />Evidence ({item.retrievedChunks.length} chunks)
                              </span>
                              <span className="text-[11px] text-blue-700">{item.embedder}</span>
                            </div>
                            {item.retrievedChunks.map((c: any) => (
                              <div key={c.id} className={`p-2 rounded-lg bg-white border text-xs space-y-1 ${
                                item.citedChunkIds?.includes(c.chunkId) ? 'border-emerald-300' : 'border-blue-100'}`}>
                                <div className="flex items-center justify-between font-mono text-[11px] gap-2">
                                  <span className="font-semibold text-blue-800">[{c.label}] {c.documentTitle}</span>
                                  <span className="text-emerald-700 font-bold shrink-0">cos {c.relevanceScore.toFixed(3)}</span>
                                </div>
                                <p className="text-slate-600 text-[11px] italic line-clamp-4">"{c.content}"</p>
                                <div className="flex items-center justify-between text-[10px] text-slate-400 flex-wrap gap-1">
                                  <span>{c.pageOrSection} · {c.authority}{item.citedChunkIds?.includes(c.chunkId) ? ' · cited' : ''}</span>
                                  <span>{c.publicationDate || c.fetchedAt}
                                    {c.sourceUrl && <a href={c.sourceUrl} target="_blank" rel="noopener noreferrer" className="ml-2 text-blue-600 underline">source ↗</a>}
                                  </span>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}

              {isProcessing && (
                <div className="space-y-4">
                  <div className="flex justify-end">
                    <div className="max-w-[85%] bg-navy-900 text-white p-3.5 rounded-2xl rounded-tr-xs shadow-xs text-xs font-medium">
                      <p>{pendingQuery}</p>
                      {selectedAttachedDoc && <p className="pt-1 text-[11px] text-teal-300">Attached: {selectedAttachedDoc.name}</p>}
                    </div>
                  </div>
                  <div className="bg-white border border-teal-200 p-4 rounded-xl shadow-xs space-y-3">
                    <div className="flex items-center justify-between text-xs font-semibold text-teal-900">
                      <span className="flex items-center gap-2"><span className="w-2 h-2 rounded-full bg-teal-500 animate-ping" />
                        {liveSteps.length ? liveSteps[liveSteps.length - 1].name : 'Routing…'}
                      </span>
                      <button onClick={() => abortRef.current?.abort()}
                              className="flex items-center gap-1 px-2 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 text-[11px]">
                        <Square className="w-3 h-3" />Cancel
                      </button>
                    </div>
                    {liveText && (
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs whitespace-pre-wrap">
                        <span className="text-[10px] font-mono text-slate-400 block mb-1">streaming from {liveModel}</span>
                        {liveText}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {error && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-900">{error}</div>}

              {chronologicalHistory.length === 0 && !isProcessing && (
                <div className="h-48 flex flex-col items-center justify-center text-center p-6 text-slate-400">
                  <Cpu className="w-10 h-10 text-slate-300 mb-2" />
                  <p className="text-xs font-semibold text-slate-700">No query in this session yet</p>
                  <p className="text-[11px] text-slate-500 max-w-sm mt-0.5">Every query is logged; the full history is on the Guardrails & Logs page.</p>
                </div>
              )}
            </div>

            {(selectedAttachedDoc || uploadMsg) && (
              <div className="px-4 py-2 bg-slate-100 border-t border-slate-200 flex items-center justify-between text-xs gap-2">
                <span className="truncate text-slate-700">
                  {selectedAttachedDoc ? <><Paperclip className="inline w-3.5 h-3.5 text-blue-600 mr-1" />Attached: {selectedAttachedDoc.name}</> : null}
                  {uploadMsg ? <span className="ml-2 text-slate-500">{uploadMsg}</span> : null}
                </span>
                {selectedAttachedDoc && (
                  <button onClick={() => setSelectedAttachedDocId('')} className="text-slate-400 hover:text-slate-600 font-semibold">Detach</button>
                )}
              </div>
            )}

            <div className="shrink-0 p-3 bg-white border-t border-slate-200 flex items-center gap-2">
              <div className="relative">
                <button onClick={() => setShowDocSelector(!showDocSelector)}
                        className={`p-2.5 rounded-xl border ${selectedAttachedDocId ? 'bg-blue-50 border-blue-300 text-blue-700' : 'bg-slate-50 border-slate-200 text-slate-500 hover:bg-slate-100'}`}
                        title="Attach or upload a document (PDF, CSV, XLSX, TXT)">
                  <Paperclip className="w-4 h-4" />
                </button>
                {showDocSelector && (
                  <div className="absolute bottom-12 left-0 w-72 bg-white rounded-xl border border-slate-200 shadow-xl p-3 z-40 space-y-2">
                    <div className="flex items-center justify-between text-xs font-bold text-slate-800 pb-1 border-b border-slate-100">
                      <span>Attach an indexed document</span>
                      <button onClick={() => fileInputRef.current?.click()} className="text-teal-600 font-semibold">+ Upload</button>
                    </div>
                    <div className="max-h-48 overflow-y-auto space-y-1">
                      {userDocuments.length === 0 && <p className="text-[11px] text-slate-400 p-2">No uploaded documents yet.</p>}
                      {userDocuments.map((doc) => (
                        <button key={doc.id} onClick={() => { setSelectedAttachedDocId(doc.id); setShowDocSelector(false); }}
                                className={`w-full text-left p-2 rounded-lg text-xs flex items-center justify-between ${
                                  selectedAttachedDocId === doc.id ? 'bg-blue-50 text-blue-800 font-semibold' : 'hover:bg-slate-50 text-slate-700'}`}>
                          <span className="truncate max-w-[180px]">{doc.name}</span>
                          <span className="text-[10px] font-mono text-slate-400">{doc.chunksCount} chunks</span>
                        </button>
                      ))}
                    </div>
                    <input ref={fileInputRef} type="file" accept=".pdf,.csv,.xlsx,.txt" onChange={handleFileUpload} className="hidden" />
                  </div>
                )}
              </div>
              <input type="text" value={inputQuery} onChange={(e) => setInputQuery(e.target.value)}
                     onKeyDown={(e) => e.key === 'Enter' && handleSend()}
                     placeholder="Ask about RBI policy, an EMI calculation, or your attached document…"
                     className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500" />
              <button onClick={handleSend} disabled={!canSend}
                      className="px-4 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white font-semibold text-xs flex items-center gap-1.5">
                <span>Send</span><Send className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        <div className="lg:col-span-5 min-w-0 min-h-0">
          <div className="bg-white rounded-2xl border border-slate-200 px-5 shadow-xs max-h-[70dvh] lg:max-h-full overflow-y-auto overscroll-contain">
            <div className="sticky top-0 z-10 flex items-center justify-between bg-white pt-5 pb-3 border-b border-slate-100">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2"><Layers className="w-4 h-4 text-teal-600" />Execution trace</h3>
              {activeResult && !isProcessing && <StatusBadge status={activeResult.status as any} size="sm" />}
            </div>
            <div className="pt-4 pb-5">
            {isProcessing ? (
              liveSteps.length ? <TraceList steps={liveSteps} /> : <p className="text-xs text-slate-400">Waiting for the first trace step…</p>
            ) : activeResult ? (
              <div className="space-y-4">
                <TraceList steps={activeResult.traceSteps} />
                <div className="p-3.5 rounded-xl bg-teal-50/60 border border-teal-200 space-y-1.5 text-xs">
                  <span className="font-bold text-teal-900 uppercase tracking-wider text-[10px] block">Why this route</span>
                  <p className="text-teal-950 leading-relaxed">{activeResult.reason}</p>
                </div>
                {activeResult.alternativeRouteConsidered && (
                  <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Alternative considered</span>
                      <span className="font-semibold text-slate-800">{activeResult.alternativeRouteConsidered}</span>
                    </div>
                    <p className="text-[11px] text-slate-600">{activeResult.rejectionReasonForAlternative}</p>
                  </div>
                )}
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  {[
                    ['Complexity', activeResult.complexityScore !== null && activeResult.complexityScore !== undefined
                      ? `${activeResult.complexityScore} / θ ${activeResult.thresholdUsed ?? '—'}` : '—'],
                    ['Total', fmtMs(activeResult.totalMs ?? activeResult.estimatedLatencyMs)],
                    ['Routing', fmtMs(activeResult.routingMs)],
                    ['Generation', fmtMs(activeResult.genMs)],
                    ['Tokens/s', activeResult.tokensPerSec ?? '—'],
                    ['Peak RAM', activeResult.peakRssMB ? `${activeResult.peakRssMB} MB` : '—'],
                    ['Peak VRAM', activeResult.peakVramMB ? `${activeResult.peakVramMB} MB` : '—'],
                    ['CPU s', activeResult.cpuTimeS ?? '—'],
                  ].map(([k, v]) => (
                    <div key={String(k)} className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                      <span className="text-[10px] text-slate-400 uppercase font-semibold block">{k}</span>
                      <span className="font-bold text-slate-900 text-xs mt-0.5 block font-mono">{String(v)}</span>
                    </div>
                  ))}
                </div>
                <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-600 space-y-1">
                  <div className="flex items-center gap-1.5 font-bold text-slate-700"><Gauge className="w-3.5 h-3.5" />Validation</div>
                  <p>Status: <span className="font-mono">{activeResult.validationStatus || '—'}</span>
                    {activeResult.attempts && activeResult.attempts.length > 0 && <> · attempts: {activeResult.attempts.map((a) => `${a.model} (${a.valid ? 'valid' : 'failed'})`).join(' → ')}</>}
                  </p>
                  {(activeResult.evidenceCheck as any)?.reason && <p>Evidence: {(activeResult.evidenceCheck as any).reason}</p>}
                  {activeResult.failureReason && <p className="text-rose-700">{activeResult.failureReason}</p>}
                  <p className="text-slate-400">CPU seconds are a resource proxy, not energy. Latency and memory are measured on this machine.</p>
                </div>
              </div>
            ) : (
              <div className="py-12 text-center text-slate-400 text-xs">Submit a query to see its trace.</div>
            )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
