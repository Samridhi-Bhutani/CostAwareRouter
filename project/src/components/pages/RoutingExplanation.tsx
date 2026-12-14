import React, { useEffect, useState } from 'react';
import { DecisionBadge } from '../common/DecisionBadge';
import { PREDEFINED_EXAMPLE_QUERIES } from '../../data/mockQueries';
import { GitFork, Play, MessageSquare } from 'lucide-react';
import * as api from '../../api/client';

interface RoutingExplanationProps {
  onSelectQueryForChat: (q?: string) => void;
  complexityThreshold: number;
}

const STEPS = [
  ['PLAN', 'Validate input and apply guardrails (validity, harmful activity, investment advice, calculation invariants, missing documents, finance-domain gate).'],
  ['PLAN', 'Extract features (calculation parameters, definition vs analysis cues, named publications, periods, recency, attached documents) and compute s(q).'],
  ['PLAN', 'Use a deterministic tool for a self-contained calculation. For evidence-based questions, check the attachment first or search the knowledge base automatically.'],
  ['ACT', 'Retrieve: attached documents → RBI knowledge base (cosine similarity, all-MiniLM-L6-v2).'],
  ['REASSESS', 'Check relevance, period coverage and conflicting evidence. If a question requires a document and the evidence is insufficient, ask for the relevant source or abstain. General questions can use direct generation.'],
  ['ACT', 'Generate with Small Qwen if s(q) < θ, else Large Qwen (grounded prompt with [S#] labels for retrieval answers).'],
  ['OBSERVE', 'Validate output: citations map to retrieved chunk IDs and numbers appear in the cited text (RAG); empty, truncated, refused or off-language answers fail (direct).'],
  ['REASSESS', 'On failure: escalate once from Small to Large Qwen (or one corrected retry for retrieval answers).'],
  ['STOP', 'Return the validated answer with sources, or abstain. Every step, duration and reason is logged.'],
];

export const RoutingExplanation: React.FC<RoutingExplanationProps> = ({ onSelectQueryForChat, complexityThreshold }) => {
  const [config, setConfig] = useState<api.ConfigResponse | null>(null);
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { api.getConfig().then(setConfig).catch(() => setConfig(null)); }, []);

  const explain = async (q: string) => {
    setQuery(q);
    setBusy(true);
    setErr(null);
    try { setResult(await api.routeOnce(q, { dryRun: true, complexityThreshold })); }
    catch (e: any) { setErr(e?.message); }
    finally { setBusy(false); }
  };

  const cd = result?.complexityDetails;
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-3">
        <h3 className="text-base font-bold text-slate-900 flex items-center gap-2"><GitFork className="w-5 h-5 text-teal-600" />Bounded routing loop</h3>
        <ol className="space-y-1.5 text-xs">
          {STEPS.map(([phase, text], i) => (
            <li key={i} className="flex gap-2"><span className="font-mono text-[10px] font-bold w-20 shrink-0 text-slate-500">{phase}</span><span className="text-slate-700">{text}</span></li>
          ))}
        </ol>
        {config && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs pt-2">
            {[
              ['θ (this session)', complexityThreshold], ['θ (server default)', config.values.complexity_threshold],
              ['Small model', config.values.small_model], ['Large model', config.values.large_model],
              ['High similarity', config.values.high_similarity_threshold], ['Low similarity', config.values.low_similarity_threshold],
              ['Similarity floor', config.values.similarity_threshold], ['Retries / escalations', config.values.max_retries],
            ].map(([k, val]) => (
              <div key={String(k)} className="p-2 rounded-lg bg-slate-50 border border-slate-200">
                <span className="text-[10px] uppercase text-slate-400 block">{k}</span><span className="font-mono font-bold">{String(val)}</span>
                <span className="text-[9px] text-slate-400 block">{config.sources[String(k).includes('θ (server') ? 'complexity_threshold' : ''] || ''}</span>
              </div>
            ))}
          </div>
        )}
        {config && (
          <p className="text-[11px] text-slate-500 font-mono">
            s(q) = {config.complexity_weights.base} + min({config.complexity_weights.word_cap}, {config.complexity_weights.per_word}·words)
            + min({config.complexity_weights.sub_question_cap}, {config.complexity_weights.per_sub_question}·(sub-questions−1))
            + min({config.complexity_weights.reasoning_cap}, {config.complexity_weights.per_reasoning_cue}·analysis cues)
            + {config.complexity_weights.analysis_opening_bonus}·[opens with an analysis verb] + {config.complexity_weights.multi_source}·[multi-source]
            + {config.complexity_weights.numbers}·[numbers], clamped to [0, 100]. Thresholds marked "calibration.json" were fitted on the dev set by scripts/calibrate.py.
          </p>
        )}
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-3">
        <h3 className="text-sm font-bold text-slate-900">Explain a routing decision (dry run: no model call, not logged)</h3>
        <div className="flex gap-2 flex-wrap">
          <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && query.trim() && explain(query)}
                 className="flex-1 min-w-[260px] px-3 py-2 rounded-lg border border-slate-200 text-xs" placeholder="Type a query…" />
          <button onClick={() => explain(query)} disabled={!query.trim() || busy} className="px-3 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold flex items-center gap-1 disabled:opacity-50"><Play className="w-3.5 h-3.5" />Explain</button>
          <button onClick={() => onSelectQueryForChat(query)} disabled={!query.trim()} className="px-3 py-2 rounded-lg border border-slate-200 text-xs flex items-center gap-1 disabled:opacity-50"><MessageSquare className="w-3.5 h-3.5" />Run in assistant</button>
        </div>
        <div className="flex flex-wrap gap-2">
          {PREDEFINED_EXAMPLE_QUERIES.map((e) => (
            <button key={e.id} onClick={() => explain(e.query)} className="text-[11px] px-2 py-1 rounded border border-slate-200 bg-slate-50 hover:bg-teal-50 truncate max-w-[260px]">{e.query}</button>
          ))}
        </div>
        {err && <p className="text-xs text-rose-700">{err}</p>}
        {result && (
          <div className="space-y-3 text-xs">
            <div className="flex items-center gap-2 flex-wrap">
              <DecisionBadge decision={result.decision} selectedModel={result.selectedModel} modelUsed={result.modelUsed} />
              <span className="font-mono">{result.status}</span>
              {result.guardrailTriggered && <span className="font-mono text-rose-700">{result.guardrailTriggered}</span>}
            </div>
            <p className="p-3 rounded-lg bg-teal-50 border border-teal-200">{result.reason}</p>
            {result.alternativeRouteConsidered && <p className="text-slate-600"><b>Alternative:</b> {result.alternativeRouteConsidered} — {result.rejectionReasonForAlternative}</p>}
            {cd && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 font-mono text-[11px] space-y-0.5">
                <div>s(q) = {cd.score} (θ = {cd.threshold}) → {cd.is_complex ? 'Large tier' : 'Small tier'}</div>
                <div>words {cd.breakdown.words} → {cd.breakdown.word_points} · sub-questions {cd.breakdown.sub_questions} → {cd.breakdown.sub_question_points} · analysis cues [{cd.breakdown.analysis_cues.join(', ')}] → {cd.breakdown.reasoning_points} · opening {cd.breakdown.analysis_opening_points} · multi-source {cd.breakdown.multi_source_points} · numbers {cd.breakdown.numbers_points}</div>
              </div>
            )}
            {result.features && (
              <div className="text-[11px] text-slate-600">
                Query type <b>{result.features.query_type}</b>; needs evidence: {String(result.features.needs_evidence)}; document cues: {result.features.document_cues.join(', ') || 'none'};
                institution cues: {result.features.institution_cues.join(', ') || 'none'}; period: {result.features.period ? `${result.features.period.month} ${result.features.period.year}` : 'none'}.
                {result.bestSimilarityScore != null && <> Best retrieval similarity {result.bestSimilarityScore}.</>}
              </div>
            )}
            <div className="space-y-1">
              {result.traceSteps.map((s: any) => (
                <div key={s.stepNumber} className="p-2 rounded bg-slate-50 border border-slate-100"><span className="font-mono text-[10px] mr-2">{s.phase}</span><b>{s.name}</b>
                  <div className="text-slate-600">{s.description}</div></div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
