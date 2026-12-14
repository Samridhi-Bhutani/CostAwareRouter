import React, { useEffect, useRef, useState } from 'react';
import { DocumentItem } from '../../types/routing';
import { Upload, Trash2, Search, Globe, BookOpen, FileText, RefreshCw, MessageSquare } from 'lucide-react';
import * as api from '../../api/client';

interface Props {
  userDocuments: DocumentItem[];
  onUploadDocument: (file: File) => Promise<string>;
  onDocumentsChanged: () => void;
  onOpenQueryInChat: (q?: string) => void;
}

export const KnowledgeBaseRAG: React.FC<Props> = ({ userDocuments, onUploadDocument, onDocumentsChanged, onOpenQueryInChat }) => {
  const [rbiDocs, setRbiDocs] = useState<api.DocumentRecord[]>([]);
  const [rbiLoad, setRbiLoad] = useState<'loading' | 'ready' | 'error'>('loading');
  const [sources, setSources] = useState<any>(null);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [busyUpload, setBusyUpload] = useState(false);
  const [preview, setPreview] = useState<{ title: string; chunks: { id: string; text: string; locator: string }[] } | null>(null);
  const [query, setQuery] = useState('');
  const [includeExternal, setIncludeExternal] = useState(false);
  const [retrieval, setRetrieval] = useState<any>(null);
  const [busyRetrieve, setBusyRetrieve] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const loadAll = () => {
    setRbiLoad('loading');
    api.listDocuments('rbi_kb').then((r) => {
      if (r.database === 'unavailable') throw new Error('Database unavailable');
      setRbiDocs(r.items);
      setRbiLoad('ready');
    }).catch(() => setRbiLoad('error'));
    api.getSources().then(setSources).catch(() => setSources(null));
  };
  useEffect(loadAll, []);

  const upload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setBusyUpload(true);
    setUploadMsg(`Extracting, chunking and embedding ${f.name}…`);
    try { setUploadMsg(`${f.name}: ${await onUploadDocument(f)}`); }
    catch (ex: any) { setUploadMsg(`${f.name}: ${ex?.message || 'upload failed'}`); }
    finally { setBusyUpload(false); e.target.value = ''; }
  };

  const remove = async (id: string) => {
    try { await api.deleteDocument(id); onDocumentsChanged(); } catch (ex: any) { setErr(ex?.message); }
  };

  const showChunks = async (id: string, title: string) => {
    try { const r = await api.documentChunks(id, 5); setPreview({ title, chunks: r.chunks }); } catch (ex: any) { setErr(ex?.message); }
  };

  const runRetrieve = async () => {
    setBusyRetrieve(true);
    setErr(null);
    try { setRetrieval(await api.retrieve(query, userDocuments.map((d) => d.id), includeExternal)); }
    catch (ex: any) { setErr(ex?.message); }
    finally { setBusyRetrieve(false); }
  };

  const refresh = async () => {
    setRefreshing(true);
    try { await api.refreshSources(); loadAll(); } catch (ex: any) { setErr(ex?.message); } finally { setRefreshing(false); }
  };

  const card = 'bg-white rounded-2xl border border-slate-200 p-5 space-y-3';

  return (
    <div className="space-y-6">
      <div className="p-4 rounded-2xl bg-blue-50/60 border border-blue-200 text-xs text-blue-950">
        Questions about a specific attachment search that attachment. Other questions can use the RBI knowledge base
        and approved external sources when needed. User documents are marked as not independently verified. Embeddings:
        all-MiniLM-L6-v2, cosine similarity, stored in an embedded persistent ChromaDB.
      </div>
      {err && <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-900">{err}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className={card}>
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold flex items-center gap-2"><FileText className="w-4 h-4 text-teal-600" />Your documents ({userDocuments.length})</h3>
            <button onClick={() => fileRef.current?.click()} disabled={busyUpload} className="px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold flex items-center gap-1 disabled:opacity-50">
              <Upload className="w-3.5 h-3.5" />Upload
            </button>
            <input ref={fileRef} type="file" accept=".pdf,.csv,.xlsx,.txt" className="hidden" onChange={upload} />
          </div>
          {uploadMsg && <p className="text-[11px] text-slate-600">{uploadMsg}</p>}
          <p className="text-[11px] text-slate-500">PDF (page numbers kept), CSV and XLSX (row groups with repeated headers), TXT. Identical files are detected by SHA-256 and not indexed twice. Files stay on this machine.</p>
          {userDocuments.length === 0 ? <p className="text-xs text-slate-400 py-4 text-center">No documents uploaded.</p> : userDocuments.map((d) => (
            <div key={d.id} className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between text-xs gap-2">
              <button onClick={() => showChunks(d.id, d.name)} className="text-left truncate">
                <span className="font-semibold">{d.name}</span>
                <span className="text-slate-400 ml-2">{d.type} · {d.chunksCount} chunks · {d.indexingStatus} · {d.uploadDate}</span>
              </button>
              <button onClick={() => remove(d.id)} className="p-1 text-slate-400 hover:text-rose-600" title="Delete from index"><Trash2 className="w-3.5 h-3.5" /></button>
            </div>
          ))}
        </div>

        <div className={card}>
          <h3 className="text-sm font-bold flex items-center gap-2"><BookOpen className="w-4 h-4 text-blue-600" />RBI knowledge base ({rbiDocs.length} documents)</h3>
          <div className="max-h-80 overflow-y-auto space-y-1.5">
            {rbiDocs.map((d) => (
              <button key={d.id} onClick={() => showChunks(d.id, d.title)} className="w-full text-left p-2 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                <div className="font-semibold truncate">{d.title}</div>
                <div className="text-[10px] text-slate-500">{d.publicationDate} · {d.chunksCount} chunks · {d.name}
                  {d.sourceUrl && <a href={d.sourceUrl} target="_blank" rel="noopener noreferrer" className="ml-2 text-blue-600 underline" onClick={(e) => e.stopPropagation()}>source ↗</a>}
                </div>
              </button>
            ))}
            {rbiLoad === 'loading' && <p role="status" className="text-xs text-slate-500">Loading RBI documents…</p>}
            {rbiLoad === 'error' && <button onClick={loadAll} className="text-xs text-teal-700 underline">Couldn’t load RBI documents. Retry</button>}
            {rbiLoad === 'ready' && rbiDocs.length === 0 && <p className="text-xs text-slate-500">No RBI documents registered yet.</p>}
          </div>
        </div>
      </div>

      <div className={card}>
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold flex items-center gap-2"><Globe className="w-4 h-4 text-indigo-600" />Approved external official sources</h3>
          <button onClick={refresh} disabled={refreshing} className="px-3 py-1.5 rounded-lg border border-slate-200 text-xs flex items-center gap-1 disabled:opacity-50">
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />Fetch now
          </button>
        </div>
        <p className="text-[11px] text-slate-500">Only these domains are ever requested: {sources?.allowed_domains?.join(', ') || '—'}. Pages are cached
          with their URL and fetch date; when the network is unavailable the cached copy is used and the answer says so.</p>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr className="text-left text-slate-500"><th className="py-1">Page</th><th>Source</th><th>Cached</th><th>Fetched</th><th>Page date</th></tr></thead>
            <tbody>
              {(sources?.cache || []).map((c: any) => (
                <tr key={c.page_id} className="border-t border-slate-100">
                  <td className="py-1.5"><a href={c.url} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">{c.title}</a></td>
                  <td>{c.source}</td><td>{c.cached ? `yes (${c.chars} chars)` : 'no'}</td>
                  <td className="font-mono text-[10px]">{c.fetched_at || '—'}</td><td className="font-mono text-[10px]">{c.publication_date || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className={card}>
        <h3 className="text-sm font-bold flex items-center gap-2"><Search className="w-4 h-4 text-teal-600" />Test retrieval</h3>
        <div className="flex gap-2 flex-wrap">
          <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && query.trim() && runRetrieve()}
                 placeholder="e.g. What did the RBI say about pre-payment charges?" className="flex-1 min-w-[240px] px-3 py-2 rounded-lg border border-slate-200 text-xs" />
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={includeExternal} onChange={(e) => setIncludeExternal(e.target.checked)} />include external</label>
          <button onClick={runRetrieve} disabled={!query.trim() || busyRetrieve} className="px-3 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold disabled:opacity-50">{busyRetrieve ? 'Searching…' : 'Retrieve'}</button>
          <button onClick={() => onOpenQueryInChat(query)} disabled={!query.trim()} className="px-3 py-2 rounded-lg border border-slate-200 text-xs flex items-center gap-1 disabled:opacity-50"><MessageSquare className="w-3.5 h-3.5" />Ask in assistant</button>
        </div>
        {retrieval && (
          <div className="space-y-2">
            <p className="text-[11px] text-slate-500">
              Best similarity {retrieval.signal.best_similarity} · {retrieval.signal.chunks} chunk(s) above the floor {retrieval.floor} · embedder {retrieval.embedder}
              {retrieval.signal.conflict ? ` · conflict: ${retrieval.signal.conflict}` : ''}
            </p>
            <p className="text-[11px] text-slate-500">Sequence: {retrieval.sequence.map((s: any) => `${s.collection} (best ${s.best_similarity ?? '—'}, ${s.passing} passing)`).join(' → ')}</p>
            {retrieval.chunks.map((c: any) => (
              <div key={c.id} className="p-2.5 rounded-lg border border-slate-200 bg-slate-50 text-xs space-y-1">
                <div className="flex justify-between gap-2 font-mono text-[11px]">
                  <span className="font-semibold text-blue-800">[{c.label}] {c.documentTitle} · {c.pageOrSection}</span>
                  <span className="text-emerald-700 font-bold">cos {c.relevanceScore.toFixed(3)}</span>
                </div>
                <p className="text-slate-600 line-clamp-4">{c.content}</p>
                <p className="text-[10px] text-slate-400">{c.authority} · {c.publicationDate || c.fetchedAt}</p>
              </div>
            ))}
            {retrieval.notes?.length > 0 && <p className="text-[11px] text-amber-700">{retrieval.notes.join(' ')}</p>}
          </div>
        )}
      </div>

      {preview && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4" onClick={() => setPreview(null)}>
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[80vh] overflow-y-auto p-5 space-y-2 text-xs" onClick={(e) => e.stopPropagation()}>
            <h3 className="text-sm font-bold">{preview.title} — first chunks</h3>
            {preview.chunks.map((c) => (
              <div key={c.id} className="p-2 rounded bg-slate-50 border border-slate-100">
                <div className="font-mono text-[10px] text-slate-400">{c.id} · {c.locator}</div>
                <p className="whitespace-pre-wrap">{c.text}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
