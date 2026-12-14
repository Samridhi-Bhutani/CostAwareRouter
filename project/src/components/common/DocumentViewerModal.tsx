import React from 'react';
import { DocumentItem } from '../../types/routing';
import { X, FileText, ExternalLink, Database, Layers, CheckCircle, Calendar, Building, HardDrive } from 'lucide-react';

interface DocumentViewerModalProps {
  document: DocumentItem | null;
  onClose: () => void;
}

export const DocumentViewerModal: React.FC<DocumentViewerModalProps> = ({
  document,
  onClose
}) => {
  if (!document) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 overflow-y-auto animate-in fade-in duration-150">
      <div 
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden"
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-start justify-between bg-slate-50">
          <div className="flex items-start gap-3">
            <div className="p-2.5 rounded-xl bg-blue-100 text-blue-700 mt-0.5">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200">
                  {document.type}
                </span>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-200 text-slate-700 font-mono">
                  {document.sourceType === 'user_upload' ? 'User Attached Document' : 'Predefined RBI Knowledge Base'}
                </span>
              </div>
              <h3 className="text-lg font-bold text-slate-900 mt-1">{document.name}</h3>
              <p className="text-xs text-slate-500 mt-0.5 flex items-center gap-3">
                <span className="flex items-center gap-1"><Building className="w-3.5 h-3.5" /> {document.institution}</span>
                <span className="flex items-center gap-1"><Calendar className="w-3.5 h-3.5" /> {document.uploadDate}</span>
                <span className="flex items-center gap-1"><HardDrive className="w-3.5 h-3.5" /> {(document.sizeKB / 1024).toFixed(2)} MB</span>
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-200 transition-colors"
            title="Close modal"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Body */}
        <div className="p-6 overflow-y-auto space-y-6">
          {/* Metadata Grid */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
              <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">Category</span>
              <span className="text-sm font-semibold text-slate-850 mt-0.5 block">{document.category}</span>
            </div>
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
              <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">Vector Chunks</span>
              <span className="text-sm font-semibold text-slate-850 mt-0.5 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-blue-600" />
                {document.indexingStatus === 'INDEXED' && document.chunksCount > 0 ? `${document.chunksCount} Chunks` : '—'}
              </span>
            </div>
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
              <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">Indexing Status</span>
              {document.indexingStatus === 'INDEXED' ? (
                <span className="text-xs font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1 mt-1">
                  <CheckCircle className="w-3 h-3 text-emerald-600" />
                  INDEXED
                </span>
              ) : (
                <span className="text-xs font-semibold text-rose-700 bg-rose-50 border border-rose-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1 mt-1">
                  <X className="w-3 h-3 text-rose-600" />
                  FAILED
                </span>
              )}
            </div>
            <div className="bg-slate-50 p-3 rounded-xl border border-slate-200">
              <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">Embedding Model</span>
              <span className="text-xs font-mono font-medium text-slate-700 mt-1 block">
                all-MiniLM-L6-v2 (ChromaDB)
              </span>
            </div>
          </div>

          {/* Source Link if Available */}
          {document.sourceUrl && (
            <div className="flex items-center justify-between p-3 rounded-xl bg-blue-50/70 border border-blue-200 text-xs">
              <span className="text-blue-900 font-medium">Official Institutional Depository:</span>
              <a
                href={document.sourceUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-blue-700 font-semibold hover:underline"
              >
                <span>{document.sourceUrl}</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          )}

          {/* Extracted Text Preview */}
          <div>
            <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider mb-2 flex items-center gap-1.5">
              <FileText className="w-4 h-4 text-slate-500" />
              Document Text Preview (Extracted)
            </h4>
            <div className="bg-slate-900 text-slate-200 font-mono text-xs p-4 rounded-xl leading-relaxed whitespace-pre-wrap border border-slate-800">
              {document.previewText}
            </div>
          </div>

          {/* Vector Chunks Breakdown */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider flex items-center gap-1.5">
                <Database className="w-4 h-4 text-blue-600" />
                Vector Chunks & Embeddings ({document.sampleChunks.length} Sample Chunks Shown)
              </h4>
              <span className="text-[11px] text-slate-400">Chunk Size: ~400 chars | Overlap: 50 chars</span>
            </div>

            <div className="space-y-2.5">
              {document.sampleChunks.map((chunk, idx) => (
                <div key={idx} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/80 hover:bg-white transition-colors">
                  <div className="flex items-center justify-between mb-1.5 text-xs">
                    <span className="font-mono font-semibold text-blue-700">Chunk #{idx + 1}</span>
                    <span className="text-[11px] text-slate-500 font-mono">ID: {document.id}_chk_{idx + 1}</span>
                  </div>
                  <p className="text-xs text-slate-800 leading-relaxed font-sans">{chunk}</p>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 border-t border-slate-200 bg-slate-50 flex items-center justify-between text-xs text-slate-500">
          <span>Vector collection managed in ChromaDB instance.</span>
          <button
            onClick={onClose}
            className="px-4 py-1.5 rounded-lg bg-slate-800 text-white font-medium hover:bg-slate-900 transition-colors"
          >
            Close Preview
          </button>
        </div>
      </div>
    </div>
  );
};
