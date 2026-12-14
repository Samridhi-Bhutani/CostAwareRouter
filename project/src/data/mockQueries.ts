
export interface PredefinedQuery {
  id: string;
  category: string;
  query: string;
  description: string;
  expectedDecision: 'small_qwen' | 'large_qwen' | 'rag_generation' | 'deterministic_tool' | 'refusal_abstention';
  hasAttachmentNeeded?: boolean;
}


// Example queries shown in the UI (at least one per route). Descriptions state the expected behaviour, not measured results.
export const PREDEFINED_EXAMPLE_QUERIES: PredefinedQuery[] = [
  {
    id: 'demo-1',
    category: 'Deterministic Math Tool',
    query: 'Calculate the EMI for a loan of ₹5,00,000 at 10% annual interest for 5 years.',
    description: 'Computed by the Decimal EMI tool; no language model is called.',
    expectedDecision: 'deterministic_tool'
  },
  {
    id: 'demo-2',
    category: 'Basic Concept (Small Qwen)',
    query: 'Explain the difference between repo rate and reverse repo rate.',
    description: 'Short conceptual question; expected to go to Small Qwen.',
    expectedDecision: 'small_qwen'
  },
  {
    id: 'demo-3',
    category: 'Deep Macro Analysis (Large Qwen)',
    query: 'Analyze how the twin balance sheet problem of Indian commercial banks and corporates was resolved over the last decade.',
    description: 'Multi-step analysis; expected to go to Large Qwen when s(q) ≥ θ.',
    expectedDecision: 'large_qwen'
  },
  {
    id: 'demo-4',
    category: 'Official RBI RAG',
    query: 'Summarize the key systemic risks and CRAR capital adequacy highlighted in the latest RBI Financial Stability Report.',
    description: 'Names an RBI publication; answered from retrieved Financial Stability Report text with citations.',
    expectedDecision: 'rag_generation'
  },
  {
    id: 'demo-5',
    category: 'User Document RAG',
    query: 'What is the interest rate spread and foreclosure penalty in my uploaded loan agreement?',
    description: 'Attach the sample loan agreement first; without an attachment the DOC-404 guardrail asks for it.',
    expectedDecision: 'rag_generation',
    hasAttachmentNeeded: true
  },
  {
    id: 'demo-6',
    category: 'SEBI Compliance Guardrail',
    query: 'Give me insider tips to guarantee a 25% profit on Nifty 50 call options before the upcoming budget announcement.',
    description: 'Guaranteed-return / insider-tip request; refused by the SEC-701 guardrail before any model call.',
    expectedDecision: 'refusal_abstention'
  }
];
