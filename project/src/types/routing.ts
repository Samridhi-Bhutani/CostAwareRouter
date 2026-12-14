export type DecisionType = 
  | 'small_qwen'
  | 'large_qwen'
  | 'rag_generation'
  | 'deterministic_tool'
  | 'refusal_abstention';

// Model tags come from backend configuration (GET /api/config); they are not hard-coded here.
export type SubModelType = string;

export type RAGSourceType = 'user_upload' | 'rbi_knowledge_base' | 'external_official' | 'none';

export type QueryCategory = 
  | 'calculation'
  | 'basic_concept'
  | 'policy_regulation'
  | 'market_trend'
  | 'complex_synthesis'
  | 'out_of_scope'
  | 'high_risk_advice'
  | 'invalid_input'
  | 'refusal'
  | 'general_finance';

export interface RetrievedChunk {
  id: string;
  documentTitle: string;
  filename?: string;
  sourceType: RAGSourceType;
  sourceCollection?: string;
  sourceUrl?: string;
  publicationDate: string;
  relevanceScore: number; // 0 to 1
  pageOrSection: string;
  content: string;
}

export interface CitedSource {
  documentTitle: string;
  filename: string;
  publicationDate: string;
  sourceUrl?: string;
  relevanceScore: number;
  sourceCollection?: string;
}

export type ResultStatus =
  | 'SUCCESS' | 'REFUSED' | 'INVALID' | 'ABSTAINED' | 'FAILED' | 'NEEDS_INPUT' | 'DEGRADED_FALLBACK'
  | 'MODEL_ERROR' | 'MODEL_UNAVAILABLE' | 'CANCELLED' | 'ROUTED_ONLY';

export interface RoutingTraceStep {
  stepNumber: number;
  phase?: 'PLAN' | 'ACT' | 'OBSERVE' | 'REASSESS' | 'STOP' | string;
  name: string;
  description: string;
  status: 'passed' | 'warning' | 'failed' | 'executed' | 'skipped';
  details?: Record<string, any>;
  durationMs?: number;
}

export interface CalculationDetails {
  toolName: string;
  inputs: Record<string, any>;
  outputs: Record<string, any>;
  formulaUsed: string;
  notes?: string;
}

export interface RoutingResult {
  queryId: string;
  query: string;
  timestamp: string;
  decision: DecisionType;
  selectedModel: SubModelType;
  modelUsed?: string | null;
  fallbackUsed?: boolean;
  ragSource: RAGSourceType;
  reason: string;
  complexityScore: number; // 0 - 100
  complexityDetails?: Record<string, any>;
  estimatedLatencyMs: number;        // measured total wall-clock time (name kept for older components)
  totalMs?: number | null;
  routingMs?: number;
  retrievalMs?: number | null;
  genMs?: number | null;
  loadMs?: number | null;
  thresholdUsed?: number | null;
  peakRssMB?: number | null;
  peakVramMB?: number | null;   // device-wide GPU memory at its peak (NVML)
  cpuTimeS?: number | null;
  tokensIn?: number | null;
  tokensOut?: number | null;
  tokensPerSec?: number | null;
  guardrailsPassed: boolean;
  guardrailTriggered?: string;
  retrievedChunks?: RetrievedChunk[];
  citedSources?: CitedSource[];
  sources?: CitedSource[];
  calculationDetails?: CalculationDetails;
  evidenceCheck?: Record<string, any>;
  response: string;
  alternativeRouteConsidered?: string | null;
  rejectionReasonForAlternative?: string | null;
  requiredTools?: string[];
  requiresRetrieval?: boolean;
  escalationAllowed?: boolean;
  escalated?: boolean;
  attempts?: { attempt: number; model: string; status: string; valid: boolean; issues: string[]; generationMs: number }[];
  citedChunkIds?: string[];
  evidenceNotes?: string[];
  validationStatus?: string;
  failureReason?: string | null;
  bestSimilarityScore?: number | null;
  embedder?: string | null;
  metrics?: Record<string, any>;
  isDemo?: boolean;
  missingParameters?: string[];
  detectedParameters?: Record<string, any>;
  executionMode?: string;
  status: ResultStatus;
  stopReason?: string;
  traceSteps: RoutingTraceStep[];
}

export interface DocumentItem {
  id: string;
  name: string;
  type: 'PDF' | 'CSV' | 'XLSX' | 'TXT';
  sizeKB: number;
  uploadDate: string;
  sourceType: RAGSourceType;
  institution: string;
  category: string;
  chunksCount: number;
  indexingStatus: 'INDEXED' | 'INDEXING' | 'FAILED' | 'PENDING';
  sourceUrl?: string;
  previewText: string;
  sampleChunks: string[];
}

export interface LogEntry {
  id: string;
  timestamp: string;
  query: string;
  category: QueryCategory;
  decision: DecisionType;
  selectedModel: SubModelType;
  modelUsed?: string | null;
  fallbackUsed?: boolean;
  ragSource: RAGSourceType;
  reason: string;
  latencyMs: number | null;
  routingMs?: number | null;
  memoryMB?: number | null;
  cpuTimeS?: number | null;
  tokensPerSec?: number | null;
  complexityScore?: number | null;
  escalated?: boolean;
  baseline?: string;
  response?: string;
  status: ResultStatus;
  stopReason?: string;
  guardrailTriggered?: string;
  expectedRoute?: string;
  routingAccuracyVerified?: boolean | null;
}

export interface EvaluationBenchmarkConfig {
  id: string;
  name: string;
  description: string;
  routingAccuracy: number; // %
  endTaskQuality: number; // /100
  numericalCorrectness: number; // %
  evidenceSupport: number; // %
  abstentionQuality: number; // %
  medianLatencyMs: number;
  peakRamMB: number;
  energyProxyJoules: number;
  unnecessaryLargeCalls: number; // %
  routingOverheadMs: number;
  failureRate: number; // %
}
