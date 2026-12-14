import React, { useState } from 'react';
import { Calculator, Coins, TrendingUp, ShieldCheck, CheckCircle2, AlertTriangle } from 'lucide-react';
import * as api from '../../api/client';

type Tab = 'emi' | 'simple_interest' | 'compound_interest';

const TABS: { id: Tab; label: string; icon: any }[] = [
  { id: 'emi', label: 'EMI', icon: Calculator },
  { id: 'simple_interest', label: 'Simple interest', icon: Coins },
  { id: 'compound_interest', label: 'Compound interest', icon: TrendingUp },
];

const FREQS = [
  { v: 1, label: 'Annually (1/yr)' }, { v: 2, label: 'Half-yearly (2/yr)' }, { v: 4, label: 'Quarterly (4/yr)' },
  { v: 12, label: 'Monthly (12/yr)' }, { v: 365, label: 'Daily (365/yr)' },
];

/** Uses the same backend endpoints (/api/tools/*) as the assistant. Fields start empty: nothing is assumed. */
export const DeterministicTools: React.FC = () => {
  const [tab, setTab] = useState<Tab>('emi');
  const [principal, setPrincipal] = useState('');
  const [rate, setRate] = useState('');
  const [tenure, setTenure] = useState('');
  const [unit, setUnit] = useState<'months' | 'years'>('months');
  const [freq, setFreq] = useState<number | ''>('');
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const months = () => {
    if (!tenure) return '';
    return unit === 'months' ? tenure : String(Number(tenure) * 12);
  };

  const run = async () => {
    setError(null);
    setResult(null);
    if (!principal || !rate || !tenure || (tab === 'compound_interest' && freq === '')) {
      setError('Fill in every field. The calculator never substitutes default values.');
      return;
    }
    setBusy(true);
    try {
      const m = months();
      const r = tab === 'emi' ? await api.toolEmi(principal, rate, m)
        : tab === 'simple_interest' ? await api.toolSimpleInterest(principal, rate, m)
        : await api.toolCompoundInterest(principal, rate, m, Number(freq));
      setResult(r);
    } catch (e: any) {
      setError(e?.message || 'Calculation failed');
    } finally {
      setBusy(false);
    }
  };

  const input = 'w-full px-3 py-2 rounded-lg border border-slate-200 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-emerald-500/20';

  return (
    <div className="space-y-6">
      <div className="bg-emerald-50/70 border border-emerald-200 rounded-2xl p-5 flex items-start gap-3">
        <ShieldCheck className="w-5 h-5 text-emerald-700 shrink-0 mt-0.5" />
        <p className="text-xs text-emerald-900 leading-relaxed">
          Deterministic calculations reduce dependence on LLM-generated arithmetic. These calculators run on the backend
          with Python <span className="font-mono">Decimal</span>, validate every input, round half-up to one paisa only on
          the final displayed values, and check each result by independent recomputation. The assistant uses the same functions.
        </p>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-2 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => { setTab(t.id); setResult(null); setError(null); }}
                  className={`flex-1 min-w-[160px] py-3 px-4 rounded-xl text-xs font-bold flex items-center justify-center gap-2 ${
                    tab === t.id ? 'bg-emerald-600 text-white' : 'text-slate-600 hover:bg-slate-50'}`}>
            <t.icon className="w-4 h-4" />{t.label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
          <label className="block text-xs font-semibold text-slate-700">Principal (₹)
            <input className={input} inputMode="decimal" placeholder="e.g. 500000" value={principal} onChange={(e) => setPrincipal(e.target.value)} />
          </label>
          <label className="block text-xs font-semibold text-slate-700">Annual interest rate (% per annum)
            <input className={input} inputMode="decimal" placeholder="e.g. 10" value={rate} onChange={(e) => setRate(e.target.value)} />
          </label>
          <div className="grid grid-cols-3 gap-2 items-end">
            <label className="col-span-2 block text-xs font-semibold text-slate-700">Tenure
              <input className={input} inputMode="decimal" placeholder={unit === 'months' ? 'e.g. 60' : 'e.g. 5'} value={tenure} onChange={(e) => setTenure(e.target.value)} />
            </label>
            <select className={input} value={unit} onChange={(e) => setUnit(e.target.value as any)}>
              <option value="months">months</option><option value="years">years</option>
            </select>
          </div>
          {tab === 'compound_interest' && (
            <label className="block text-xs font-semibold text-slate-700">Compounding frequency (required)
              <select className={input} value={freq} onChange={(e) => setFreq(e.target.value === '' ? '' : Number(e.target.value))}>
                <option value="">Select…</option>
                {FREQS.map((f) => <option key={f.v} value={f.v}>{f.label}</option>)}
              </select>
            </label>
          )}
          {tab === 'emi' && <p className="text-[11px] text-slate-500">EMI uses whole months and a monthly reducing balance. Limits: rate 0.01–40%, tenure 1–600 months.</p>}
          <button onClick={run} disabled={busy} className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-bold">
            {busy ? 'Calculating…' : 'Calculate'}
          </button>
          {error && <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-900 flex gap-2"><AlertTriangle className="w-4 h-4 shrink-0" />{error}</div>}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-6 space-y-4">
          {!result ? (
            <p className="text-xs text-slate-400 text-center py-16">Enter the inputs and press Calculate.</p>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">{result.tool_name}</h3>
                <span className={`text-[11px] font-semibold flex items-center gap-1 ${result.verified_by_recomputation ? 'text-emerald-700' : 'text-rose-700'}`}>
                  <CheckCircle2 className="w-3.5 h-3.5" />{result.verified_by_recomputation ? 'Verified by recomputation' : 'Recomputation mismatch'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-3">
                {Object.entries(result.display).map(([k, v]) => (
                  <div key={k} className="p-3 rounded-xl bg-emerald-50/60 border border-emerald-100">
                    <span className="text-[10px] uppercase font-semibold text-slate-500 block">{k.replace(/_/g, ' ')}</span>
                    <span className="text-lg font-bold font-mono text-slate-900">{String(v)}</span>
                  </div>
                ))}
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-[11px] font-mono text-slate-600 space-y-1">
                <div>Formula: {result.formula}</div>
                <div>Substituted: {result.substituted}</div>
                <div>Inputs: {Object.entries(result.inputs).map(([k, v]) => `${k}=${v}`).join(', ')}</div>
                <div>Rounding: {result.rounding_rule}</div>
                {result.note && <div>Note: {result.note}</div>}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
