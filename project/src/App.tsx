import React, { useState, useEffect, useCallback } from 'react';
import { PageId, Sidebar } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { OverviewDashboard } from './components/pages/OverviewDashboard';
import { FinancialAssistant, RunHandlers } from './components/pages/FinancialAssistant';
import { RoutingExplanation } from './components/pages/RoutingExplanation';
import { KnowledgeBaseRAG } from './components/pages/KnowledgeBaseRAG';
import { DeterministicTools } from './components/pages/DeterministicTools';
import { GuardrailsAndLogs } from './components/pages/GuardrailsAndLogs';
import { EvaluationBenchmarking } from './components/pages/EvaluationBenchmarking';
import { ArchitecturePage } from './components/pages/ArchitecturePage';
import { simulateRouting } from './demo/routerSimulator';
import { RoutingResult, DocumentItem, LogEntry } from './types/routing';
import * as api from './api/client';
import { Menu, X } from 'lucide-react';

const DEMO_KEY = 'router_demo_mode';

function toDocumentItem(d: api.DocumentRecord): DocumentItem {
  const t = (d.type || 'TXT').toUpperCase();
  return {
    id: d.id,
    name: d.name,
    type: (['PDF', 'CSV', 'XLSX', 'TXT'].includes(t) ? t : 'TXT') as DocumentItem['type'],
    sizeKB: d.sizeKB,
    uploadDate: (d.uploadDate || '').slice(0, 10),
    sourceType: (d.sourceType as DocumentItem['sourceType']) || 'user_upload',
    institution: d.publisher || (d.collection === 'user_docs' ? 'User upload' : 'Reserve Bank of India'),
    category: d.collection,
    chunksCount: d.chunksCount,
    indexingStatus: (d.indexingStatus as DocumentItem['indexingStatus']) || 'INDEXED',
    sourceUrl: d.sourceUrl,
    previewText: d.title || d.name,
    sampleChunks: [],
  };
}

export function App() {
  const [currentPage, setCurrentPage] = useState<PageId>('overview');
  const [health, setHealth] = useState<api.Health | null>(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [complexityThreshold, setComplexityThreshold] = useState<number>(60);
  const [userDocuments, setUserDocuments] = useState<DocumentItem[]>([]);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [activeResult, setActiveResult] = useState<RoutingResult | null>(null);
  const [chatHistory, setChatHistory] = useState<RoutingResult[]>([]);   // this session only; the database holds the full log
  const [prefilledAssistantQuery, setPrefilledAssistantQuery] = useState<string>('');
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState<boolean>(false);
  const [demoMode, setDemoMode] = useState<boolean>(() => {
    try { return localStorage.getItem(DEMO_KEY) === 'true'; } catch { return false; }
  });

  const toggleDemo = () => {
    setDemoMode((d) => {
      try { localStorage.setItem(DEMO_KEY, String(!d)); } catch { /* storage unavailable */ }
      return !d;
    });
    setChatHistory([]);
    setActiveResult(null);
  };

  const fetchStats = useCallback(async () => {
    try { setStats(await api.getStats()); } catch { setStats(null); }
  }, []);

  const fetchLogs = useCallback(async () => {
    try {
      const page = await api.getLogs({ page_size: 200, source: 'live' });
      setLogs(page.items as LogEntry[]);
    } catch { /* backend offline: keep what we have */ }
  }, []);

  const fetchDocuments = useCallback(async () => {
    try {
      const r = await api.listDocuments('user_docs');
      setUserDocuments(r.items.map(toDocumentItem));
    } catch { /* offline */ }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let online = false;
    let thresholdLoaded = false;
    let missedBackendChecks = 0;
    let missedHealthChecks = 0;

    const pollStatus = async () => {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]);
      const [healthResult, configResult] = await Promise.allSettled([
        api.getHealth(signal),
        api.getConfig(signal),
      ]);
      if (controller.signal.aborted) return;

      if (healthResult.status === 'fulfilled') {
        setHealth(healthResult.value);
        missedHealthChecks = 0;
      } else if (++missedHealthChecks >= 2) {
        setHealth(null);
      }

      if (configResult.status === 'fulfilled' && !thresholdLoaded) {
        setComplexityThreshold(Number(configResult.value.values.complexity_threshold));
        thresholdLoaded = true;
      }

      if (healthResult.status === 'fulfilled' || configResult.status === 'fulfilled') {
        missedBackendChecks = 0;
        if (!online) {
          online = true;
          setBackendOnline(true);
          fetchStats();
          fetchLogs();
          fetchDocuments();
        }
      } else if (++missedBackendChecks >= 2) {
        online = false;
        setBackendOnline(false);
      }

      timer = setTimeout(pollStatus, 10000);
    };

    pollStatus();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [fetchStats, fetchLogs, fetchDocuments]);

  // Live updates: new log rows are pushed by the backend over SSE.
  useEffect(() => {
    if (!backendOnline || demoMode) return;
    const close = api.subscribeLogs((row) => {
      setLogs((prev) => [row as LogEntry, ...prev.filter((l) => l.id !== row.id)].slice(0, 500));
      fetchStats();
    });
    return close;
  }, [backendOnline, demoMode, fetchStats]);

  const handleRunQuery = async (queryText: string, attachedDocs: DocumentItem[] = [], h: RunHandlers = {}): Promise<RoutingResult> => {
    let result: RoutingResult;
    if (demoMode) {
      result = simulateRouting(queryText, { complexityThreshold, attachedDocuments: attachedDocs });
      result = { ...result, isDemo: true, reason: `[DEMO – simulated, not measured] ${result.reason}` };
    } else {
      result = await api.routeStream(queryText,
        { attachedDocs: attachedDocs.map((d) => d.id), complexityThreshold },
        { onStep: h.onStep, onToken: h.onToken, signal: h.signal });
    }
    setActiveResult(result);
    setChatHistory((prev) => [result, ...prev]);
    return result;
  };

  const handleUploadDocument = async (file: File): Promise<string> => {
    const r = await api.uploadDocument(file);
    await fetchDocuments();
    return r.duplicate ? `Already indexed (${r.chunk_count} chunks).` : `Indexed ${r.chunk_count} chunks.`;
  };

  const handleNavigateToAssistant = (queryToFill?: string) => {
    if (queryToFill) setPrefilledAssistantQuery(queryToFill);
    setCurrentPage('assistant');
    setIsMobileMenuOpen(false);
  };

  const handleSelectPage = (page: PageId) => {
    setCurrentPage(page);
    setIsMobileMenuOpen(false);
    if (page === 'overview' || page === 'guardrails_logs') { fetchStats(); fetchLogs(); }
    if (page === 'knowledge_base' || page === 'assistant') fetchDocuments();
  };

  return (
    <div className="flex min-h-screen bg-slate-100 font-sans text-slate-850">
      {isMobileMenuOpen && (
        <div className="fixed inset-0 z-40 bg-slate-900/60 lg:hidden" onClick={() => setIsMobileMenuOpen(false)} />
      )}
      <div className={`fixed inset-y-0 left-0 z-50 h-dvh transform lg:sticky lg:top-0 lg:self-start lg:translate-x-0 transition-transform duration-200 ease-in-out ${
        isMobileMenuOpen ? 'translate-x-0' : '-translate-x-full'}`}>
        <Sidebar currentPage={currentPage} onSelectPage={handleSelectPage} attachedDocCount={userDocuments.length} />
      </div>

      <div className={`flex-1 flex flex-col min-w-0 ${currentPage === 'assistant' ? 'lg:h-dvh lg:min-h-[480px]' : ''}`}>
        <div className="lg:hidden bg-navy-900 text-white px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <button onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)} className="p-1 rounded-md text-slate-300 hover:text-white">
              {isMobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
            <span className="font-bold text-sm">Cost-Aware AI Router</span>
          </div>
          <span className="text-xs font-mono text-teal-400">{demoMode ? 'DEMO' : backendOnline ? 'live' : 'offline'}</span>
        </div>

        <Header currentPage={currentPage} health={health} backendOnline={backendOnline} demoMode={demoMode}
                onToggleDemo={toggleDemo} />

        <main className="min-h-0 flex-1 p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {currentPage === 'overview' && (
            <OverviewDashboard logs={logs} stats={stats} backendOnline={backendOnline}
              onNavigateToAssistant={handleNavigateToAssistant} onNavigateToLogs={() => setCurrentPage('guardrails_logs')} />
          )}
          {currentPage === 'assistant' && (
            <FinancialAssistant
              onRunQuery={handleRunQuery}
              userDocuments={userDocuments}
              onUploadDocument={handleUploadDocument}
              activeResult={activeResult}
              history={chatHistory}
              onSelectResult={(res) => setActiveResult(res)}
              initialQuery={prefilledAssistantQuery}
              onClearInitialQuery={() => setPrefilledAssistantQuery('')}
              complexityThreshold={complexityThreshold}
              onThresholdChange={setComplexityThreshold}
              backendOnline={backendOnline}
              demoMode={demoMode}
            />
          )}
          {currentPage === 'routing_explanation' && (
            <RoutingExplanation onSelectQueryForChat={handleNavigateToAssistant} complexityThreshold={complexityThreshold} />
          )}
          {currentPage === 'knowledge_base' && (
            <KnowledgeBaseRAG userDocuments={userDocuments} onUploadDocument={handleUploadDocument}
              onDocumentsChanged={fetchDocuments} onOpenQueryInChat={handleNavigateToAssistant} />
          )}
          {currentPage === 'deterministic_tools' && <DeterministicTools />}
          {currentPage === 'guardrails_logs' && (
            <GuardrailsAndLogs logs={logs} onOpenInAssistant={handleNavigateToAssistant} onRefreshLogs={fetchLogs} />
          )}
          {currentPage === 'evaluation_benchmarks' && <EvaluationBenchmarking />}
          {currentPage === 'architecture' && <ArchitecturePage health={health} backendOnline={backendOnline} />}
        </main>
      </div>
    </div>
  );
}

export default App;
