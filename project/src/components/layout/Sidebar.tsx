import React from 'react';
import { 
  LayoutDashboard, 
  Bot, 
  GitFork, 
  BookOpen, 
  Calculator, 
  ShieldCheck, 
  Activity, 
  BarChart3, 
  Database,
  ExternalLink,
  ChevronRight
} from 'lucide-react';

export type PageId = 
  | 'overview'
  | 'assistant'
  | 'routing_explanation'
  | 'knowledge_base'
  | 'deterministic_tools'
  | 'guardrails_logs'
  | 'evaluation_benchmarks'
  | 'architecture';

interface SidebarProps {
  currentPage: PageId;
  onSelectPage: (page: PageId) => void;
  attachedDocCount: number;
}

interface NavItem {
  id: PageId;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
  category: 'Core' | 'Intelligence' | 'Governance & System';
}

const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview Dashboard', shortLabel: 'Overview', icon: LayoutDashboard, category: 'Core' },
  { id: 'assistant', label: 'Financial AI Assistant', shortLabel: 'AI Assistant', icon: Bot, category: 'Core' },
  { id: 'routing_explanation', label: 'Routing Explanation', shortLabel: 'Router Logic', icon: GitFork, category: 'Intelligence' },
  { id: 'knowledge_base', label: 'Finance Knowledge Base / RAG', shortLabel: 'RAG Knowledge', icon: BookOpen, category: 'Intelligence' },
  { id: 'deterministic_tools', label: 'Deterministic Tools', shortLabel: 'Financial Math', icon: Calculator, category: 'Intelligence' },
  { id: 'guardrails_logs', label: 'Guardrails & Telemetry Logs', shortLabel: 'Safety & MySQL', icon: ShieldCheck, category: 'Governance & System' },
  { id: 'evaluation_benchmarks', label: 'Evaluation & Benchmarks', shortLabel: 'Benchmarks', icon: BarChart3, category: 'Governance & System' },
  { id: 'architecture', label: 'Architecture & Status', shortLabel: 'Architecture', icon: Database, category: 'Governance & System' },
];

export const Sidebar: React.FC<SidebarProps> = ({
  currentPage,
  onSelectPage,
  attachedDocCount
}) => {
  const categories = ['Core', 'Intelligence', 'Governance & System'] as const;

  return (
    <aside className="w-72 h-full bg-navy-900 text-slate-300 flex flex-col shrink-0 border-r border-navy-800 select-none">
      {/* Brand Header */}
      <div className="p-5 border-b border-navy-800">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-teal-500 to-blue-600 flex items-center justify-center text-white shadow-md shadow-teal-500/20 font-bold text-lg">
            ₹
          </div>
          <div>
            <h1 className="text-base font-bold text-white tracking-tight flex items-center gap-1.5">
              Cost-Aware AI Router
            </h1>
            <p className="text-[11px] text-slate-400 font-medium">Indian Financial Workflows</p>
          </div>
        </div>

        <p className="mt-4 px-3 text-[11px] text-slate-400">Live component status is shown in the page header.</p>
      </div>

      {/* Navigation List */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 py-4 space-y-6">
        {categories.map((cat) => {
          const items = NAV_ITEMS.filter((item) => item.category === cat);
          return (
            <div key={cat} className="space-y-1">
              <span className="px-3 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                {cat}
              </span>
              <div className="space-y-0.5 pt-1">
                {items.map((item) => {
                  const Icon = item.icon;
                  const isActive = currentPage === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => onSelectPage(item.id)}
                      className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-xs font-medium transition-all ${
                        isActive
                          ? 'bg-teal-500/15 text-teal-300 border border-teal-500/30 shadow-xs'
                          : 'text-slate-300 hover:text-white hover:bg-navy-800/70 border border-transparent'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 truncate">
                        <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-teal-400' : 'text-slate-400'}`} />
                        <span className="truncate">{item.label}</span>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {item.id === 'knowledge_base' && attachedDocCount > 0 && (
                          <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-blue-500/20 text-blue-300 border border-blue-500/30">
                            {attachedDocCount} doc{attachedDocCount > 1 ? 's' : ''}
                          </span>
                        )}
                        {item.badge && (
                          <span
                            className={`px-1.5 py-0.5 text-[9px] font-semibold rounded uppercase tracking-wider ${
                              item.badge === 'MySQL Live'
                                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                                : item.badge === 'Deterministic'
                                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                                : 'bg-slate-700 text-slate-300'
                            }`}
                          >
                            {item.badge}
                          </span>
                        )}
                        {isActive && <ChevronRight className="w-3.5 h-3.5 text-teal-400" />}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* Sidebar Footer with RBI Source link & Disclaimer */}
      <div className="p-4 border-t border-navy-800 bg-navy-950/50 space-y-3">
        <a
          href="https://dbie.rbi.org.in/"
          target="_blank"
          rel="noreferrer"
          className="flex items-center justify-between p-2 rounded-lg bg-navy-800/60 hover:bg-navy-800 text-[11px] text-slate-300 border border-navy-700/50 transition-colors"
        >
          <div className="flex items-center gap-2 truncate">
            <Database className="w-3.5 h-3.5 text-teal-400 shrink-0" />
            <span className="truncate">Official RBI DBIE Portal</span>
          </div>
          <ExternalLink className="w-3 h-3 text-slate-400 shrink-0" />
        </a>

        <p className="text-[10px] text-slate-400 leading-tight">
          Research prototype. Not personalised financial or investment advice.
        </p>
      </div>
    </aside>
  );
};
