import React from 'react';
import { DecisionType } from '../../types/routing';
import { Cpu, Database, Wrench, ShieldAlert, Sparkles } from 'lucide-react';

interface DecisionBadgeProps {
  decision: DecisionType;
  selectedModel?: string;
  modelUsed?: string | null;
  fallbackUsed?: boolean;
  showIcon?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

export const DecisionBadge: React.FC<DecisionBadgeProps> = ({
  decision,
  selectedModel,
  modelUsed,
  fallbackUsed,
  showIcon = true,
  size = 'md'
}) => {
  const getBadgeConfig = () => {
    switch (decision) {
      case 'small_qwen':
        return {
          label: 'Small Qwen',
          sublabel: 'Low Compute',
          bg: 'bg-teal-50 border-teal-200 text-teal-800',
          dot: 'bg-teal-500',
          icon: Cpu,
        };
      case 'large_qwen':
        return {
          label: 'Large Qwen',
          sublabel: 'High Reasoning',
          bg: 'bg-amber-50 border-amber-200 text-amber-800',
          dot: 'bg-amber-500',
          icon: Sparkles,
        };
      case 'rag_generation':
        return {
          // model tags are configurable, so show the actual tag instead of guessing the tier from its name
          label: (modelUsed || selectedModel) && (modelUsed || selectedModel) !== 'None'
            ? `RAG → ${modelUsed || selectedModel}`
            : 'Retrieval + Qwen',
          sublabel: 'Retrieved Context',
          bg: 'bg-blue-50 border-blue-200 text-blue-800',
          dot: 'bg-blue-600',
          icon: Database,
        };
      case 'deterministic_tool':
        return {
          label: 'Deterministic Tool',
          sublabel: 'Closed-form Arithmetic',
          bg: 'bg-emerald-50 border-emerald-200 text-emerald-800',
          dot: 'bg-emerald-500',
          icon: Wrench,
        };
      case 'refusal_abstention':
        return {
          label: 'Refusal / Safe Abstention',
          sublabel: 'Responsible AI Gate',
          bg: 'bg-rose-50 border-rose-200 text-rose-800',
          dot: 'bg-rose-500',
          icon: ShieldAlert,
        };
    }
  };

  const config = getBadgeConfig();
  const Icon = config.icon;

  const sizeClasses = {
    sm: 'text-xs px-2 py-0.5 gap-1',
    md: 'text-xs px-2.5 py-1 gap-1.5 font-medium',
    lg: 'text-sm px-3 py-1.5 gap-2 font-semibold'
  }[size];

  return (
    <div className="inline-flex items-center gap-1.5 flex-wrap">
      <span
        className={`inline-flex items-center rounded-full border shadow-xs transition-all ${config.bg} ${sizeClasses}`}
        title={`${config.label} - ${config.sublabel}`}
      >
        <span className={`w-1.5 h-1.5 rounded-full ${config.dot}`} />
        {showIcon && <Icon className={size === 'sm' ? 'w-3 h-3' : 'w-3.5 h-3.5'} />}
        <span>{config.label}</span>
      </span>

      {fallbackUsed && (
        <span
          className="inline-flex items-center px-1.5 py-0.5 rounded-md bg-orange-100 text-orange-800 border border-orange-300 text-[10px] font-bold tracking-tight"
          title="Degraded fallback: the large model was selected but is not installed, so the small model ran"
        >
          Fallback
        </span>
      )}

      {modelUsed && modelUsed !== selectedModel && (
        <span
          className="inline-flex items-center px-1.5 py-0.5 rounded-md bg-slate-100 text-slate-700 border border-slate-300 text-[10px] font-mono"
          title={`Ran actual model: ${modelUsed}`}
        >
          Ran: {modelUsed}
        </span>
      )}
    </div>
  );
};

export const StatusBadge: React.FC<{ status: string; size?: 'sm' | 'md' }> = ({
  status,
  size = 'sm'
}) => {
  const getStyle = () => {
    switch (status) {
      case 'SUCCESS':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200';
      case 'REFUSED':
        return 'bg-rose-50 text-rose-700 border-rose-200';
      case 'INVALID':
        return 'bg-amber-50 text-amber-700 border-amber-200';
      case 'ABSTAINED':
        return 'bg-amber-100 text-amber-800 border-amber-300';
      case 'NEEDS_INPUT':
        return 'bg-purple-50 text-purple-700 border-purple-200';
      case 'DEGRADED_FALLBACK':
        return 'bg-orange-100 text-orange-800 border-orange-300 font-semibold';
      case 'MODEL_ERROR':
      case 'FAILED':
        return 'bg-red-50 text-red-700 border-red-300 font-semibold';
      default:
        return 'bg-slate-100 text-slate-700 border-slate-200';
    }
  };

  const px = size === 'sm' ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-1 text-xs';

  return (
    <span
      className={`inline-flex items-center rounded-full font-bold uppercase tracking-wider border ${getStyle()} ${px}`}
    >
      {status.replace(/_/g, ' ')}
    </span>
  );
};
