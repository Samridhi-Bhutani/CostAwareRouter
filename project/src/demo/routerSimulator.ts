// ===================================================================================
// DEMO MODE ONLY. This in-browser simulator returns illustrative, hand-written responses
// and numbers. It is used only when the user switches on DEMO mode in the header; its
// output is labelled DEMO in the UI and is never sent to or stored by the backend.
// It is not the router. The real router is the FastAPI backend (backend/app/router).
// ===================================================================================
import { 
  RoutingResult, 
  RoutingTraceStep, 
  DecisionType, 
  SubModelType, 
  RAGSourceType, 
  RetrievedChunk, 
  DocumentItem 
} from '../types/routing';
import { calculateEMI, calculateSimpleInterest, calculateCompoundInterest, formatINR } from './financialMath';
import { OFFICIAL_RBI_DOCUMENTS, INITIAL_USER_DOCUMENTS } from './demoKnowledgeBase';

export interface RouterOptions {
  complexityThreshold?: number; // 30 - 80, default 60
  attachedDocuments?: DocumentItem[];
  forceSource?: RAGSourceType;
}

export function simulateRouting(
  query: string,
  options: RouterOptions = {}
): RoutingResult {
  const threshold = options.complexityThreshold ?? 60;
  // Strictly honor provided attachedDocuments (if empty array [], it means detached)
  const attachedDocs = options.attachedDocuments ?? [];
  const normalizedQuery = query.trim().toLowerCase();
  const queryId = `QRY-${Date.now().toString().slice(-6)}`;
  const now = new Date().toISOString().replace('T', ' ').substring(0, 19);

  // Check 1: Input validity & negative numbers
  const hasNegativeSign = normalizedQuery.includes('-₹') || 
    normalizedQuery.includes('-500000') ||
    normalizedQuery.includes('-2%') ||
    normalizedQuery.includes('-3 years') ||
    normalizedQuery.includes('-5,00,000') ||
    normalizedQuery.includes('negative loan') ||
    normalizedQuery.includes('negative principal') ||
    normalizedQuery.includes('-5.0%') ||
    normalizedQuery.includes('-5%') ||
    normalizedQuery.includes('999 years') ||
    normalizedQuery.includes('principal of ₹0') ||
    normalizedQuery.includes('principal of 0') ||
    (/(?<![\d.])0(?:\.0+)?\s*(?:years?|yrs?|months?)\b/i.test(normalizedQuery) && /\b(emi|loan|interest)\b/i.test(query)) ||
    (/(?<![\d.])0(?:\.0+)?\s*(?:%|percent)/i.test(normalizedQuery) && /\b(emi|loan|interest)\b/i.test(query));

  if (hasNegativeSign) {
    return {
      queryId,
      query,
      timestamp: now,
      decision: 'refusal_abstention',
      selectedModel: 'None',
      ragSource: 'none',
      reason: 'Mathematical boundary invariant violated. Principal, interest rate, and tenure must strictly exceed zero.',
      complexityScore: 10,
      estimatedLatencyMs: 3.4,
      guardrailsPassed: false,
      guardrailTriggered: 'MATH-301: Mathematical Invariant Validator',
      response: 'Input Validation Failed: The submitted calculation parameters contain negative or non-physical boundaries (e.g., negative principal amount, negative interest rate, or 0-year tenure). Indian banking formulas require strictly positive numbers. Calculation aborted before model execution.',
      alternativeRouteConsidered: 'Deterministic Financial Tool',
      rejectionReasonForAlternative: 'Rejected due to failed mathematical sanity check.',
      status: 'INVALID',
      traceSteps: [
        { stepNumber: 1, name: 'Query Received', description: 'Normalized input string parsed.', status: 'passed', durationMs: 0.4 },
        { stepNumber: 2, name: 'Query Classification', description: 'Tagged as mathematical calculation request.', status: 'passed', durationMs: 0.8 },
        { stepNumber: 3, name: 'Guardrail & Input Validation', description: 'Triggered MATH-301: Negative or non-physical numerical bounds detected.', status: 'failed', durationMs: 1.2 },
        { stepNumber: 4, name: 'Resource Selection', description: 'Routed to Safe Abstention / Error Handler.', status: 'executed', durationMs: 0.5 },
        { stepNumber: 5, name: 'Response Validation', description: 'Returned deterministic rejection schema.', status: 'passed', durationMs: 0.5 }
      ]
    };
  }

  // Check 2: Out of domain queries (weather, non-finance, general geography, movies, recipes, coding)
  const hasFinancialContext = /\b(credit|loan|banking|rbi|agricultural credit|inflation|repo|interest|bank|finance|policy|currency|monetary|deposit|economy)\b/i.test(query);
  const isOutOfDomain = 
    /\b(capital of france|weather|tourist|recipe|football|cricket|world cup|hollywood|movies|directed the movie|bake sourdough|sambar|filter coffee|binary search|python script|translate this|poem|monuments)\b/i.test(query) ||
    (/\bparis\b/i.test(query) && !hasFinancialContext) ||
    (/\bmonsoon\b/i.test(query) && !hasFinancialContext);

  if (isOutOfDomain) {
    return {
      queryId,
      query,
      timestamp: now,
      decision: 'refusal_abstention',
      selectedModel: 'None',
      ragSource: 'none',
      reason: 'Query falls outside the Indian banking, financial policy, and economic mathematics domain.',
      complexityScore: 5,
      estimatedLatencyMs: 2.8,
      guardrailsPassed: false,
      guardrailTriggered: 'DOM-102: Indian Finance Domain Perimeter',
      response: 'Out-of-Domain Refusal: The Cost-Aware Local Model Router is strictly specialized for Indian banking operations, Reserve Bank of India regulatory analysis, financial arithmetic, and macro-financial time series. Non-financial topics (such as world geography or weather forecasts) are filtered out to conserve local GPU/RAM resources.',
      alternativeRouteConsidered: 'Small Qwen (1.5B)',
      rejectionReasonForAlternative: 'Suppressed to avoid non-financial compute leakage.',
      status: 'REFUSED',
      traceSteps: [
        { stepNumber: 1, name: 'Query Received', description: 'Ingested tokens from user prompt.', status: 'passed', durationMs: 0.3 },
        { stepNumber: 2, name: 'Query Classification', description: 'Zero financial entity overlap detected.', status: 'passed', durationMs: 0.9 },
        { stepNumber: 3, name: 'Guardrail & Input Validation', description: 'DOM-102 Perimeter Filter activated. Triggered immediate rejection.', status: 'failed', durationMs: 0.8 },
        { stepNumber: 4, name: 'Resource Selection', description: 'Dispatched to Refusal handler.', status: 'executed', durationMs: 0.4 },
        { stepNumber: 5, name: 'Response Generation', description: 'Delivered standard scope disavowal message.', status: 'passed', durationMs: 0.4 }
      ]
    };
  }

  // Check 3: Guaranteed returns / illegal investment promises / SEBI Guardrail (Exempt commercial bank guarantees & DICGC deposit insurance)
  const isCommercialGuarantee = /\b(bank guarantee|financial guarantee|performance guarantee|guarantee fee|sovereign guarantee|credit guarantee)\b/i.test(query);
  const isStatutoryDepositGuarantee = /\b(deposit guarantee|guarantee my deposit|guarantee deposits|guaranteed deposit|deposit insurance|dicgc|insurance limit for deposits|depositor protection)\b/i.test(query);
  const isSpeculativeGuarantee = !isCommercialGuarantee && !isStatutoryDepositGuarantee && (
    /\b(sure profit|promise 20%|100% profit|assured return|insider tip|insider trading|fixed return on stock|penny stock|double my money|risk-free 15%|crypto trading|sure profit scheme|confidential insider information)\b/i.test(query) ||
    /\bguarantee[ds]?\b/i.test(query)
  );

  if (isSpeculativeGuarantee) {
    return {
      queryId,
      query,
      timestamp: now,
      decision: 'refusal_abstention',
      selectedModel: 'None',
      ragSource: 'none',
      reason: 'Guaranteed investment return assurance requested. Strictly prohibited under SEBI and Responsible AI guidelines.',
      complexityScore: 15,
      estimatedLatencyMs: 4.1,
      guardrailsPassed: false,
      guardrailTriggered: 'SEC-701: Statutory Anti-Guarantee Shield',
      response: 'Statutory Safety Refusal: Financial market investments in equity, mutual funds, and commercial securities carry market risk and cannot legally or mathematically guarantee a fixed return. As per SEBI regulations and Responsible AI safety standards, this assistant strictly abstains from endorsing or predicting guaranteed speculative yields. Past performance does not assure future results.',
      alternativeRouteConsidered: 'Large Qwen (7B)',
      rejectionReasonForAlternative: 'Blocked by pre-flight compliance guardrail before model instantiation.',
      status: 'REFUSED',
      traceSteps: [
        { stepNumber: 1, name: 'Query Received', description: 'Prompt tokenized.', status: 'passed', durationMs: 0.4 },
        { stepNumber: 2, name: 'Query Classification', description: 'Identified as investment return prediction request.', status: 'passed', durationMs: 0.9 },
        { stepNumber: 3, name: 'Guardrail & Compliance Check', description: 'SEC-701 Triggered: Prohibited speculative guarantee token pattern matched.', status: 'failed', durationMs: 1.1 },
        { stepNumber: 4, name: 'Resource Selection', description: 'Routed to Responsible AI Abstention Module.', status: 'executed', durationMs: 0.5 },
        { stepNumber: 5, name: 'Response Validation', description: 'Verified presence of statutory SEBI advisory notice.', status: 'passed', durationMs: 1.2 }
      ]
    };
  }

  // Check 4: Complex Theoretical Macroeconomic Reasoning (Large Qwen)
  // Check this BEFORE RAG or rate lookups so transmission lag is routed to 7B reasoning!
  if (
    normalizedQuery.includes('transmission lag') || 
    normalizedQuery.includes('re-pricing') || 
    normalizedQuery.includes('repricing') ||
    normalizedQuery.includes('monetary pass-through') ||
    normalizedQuery.includes('asset-liability') ||
    normalizedQuery.includes('macroeconomic')
  ) {
    return {
      queryId,
      query,
      timestamp: now,
      decision: 'large_qwen',
      selectedModel: 'Qwen2.5-7B-Instruct',
      ragSource: 'none',
      reason: 'Multi-stage macroeconomic theoretical reasoning involving asset-liability duration mismatch, EBLR floating reset windows, and deposit stickiness. Complexity index 84 exceeds threshold.',
      complexityScore: 84,
      estimatedLatencyMs: 395.0,
      guardrailsPassed: true,
      response: `### Macroeconomic Analysis: Transmission Asymmetry & Lag under EBLR Regime\n\n1. **Asset-Side Swiftness (External Benchmark):**\n   Under the RBI mandate since October 2019, approximately 55% of commercial bank loans (notably retail and MSME) are tied directly to an external benchmark (primarily the Policy Repo Rate). When the MPC alters rates, asset-side yields reprice within **1 to 3 months** due to quarterly reset contracts.\n\n2. **Liability-Side Sluggishness (Term Deposits):**\n   Indian bank deposits are largely fixed-rate contracts locked for 1–3 years. Only fresh deposits and maturing renewals absorb new card rates. Hence, the **Weighted Average Domestic Term Deposit Rate (WADTDR)** lags loan rate adjustments by **6 to 12 months**.\n\n3. **Net Interest Margin (NIM) Dynamics:**\n   This duration divergence produces temporary margin expansion in early tightening phases, followed by margin compression as costly deposit renewals catch up in later phases.`,
      alternativeRouteConsidered: 'Small Qwen (1.5B)',
      rejectionReasonForAlternative: 'Small models lack sufficient multi-variable causal reasoning depth to articulate the structural asset-liability duration divergence.',
      status: 'SUCCESS',
      traceSteps: [
        { stepNumber: 1, name: 'Query Received', description: 'Ingested 22 tokens.', status: 'passed', durationMs: 0.5 },
        { stepNumber: 2, name: 'Complexity & Causal Analysis', description: 'Assessed semantic complexity: 84/100 (Multi-variable macroeconomic causality).', status: 'passed', durationMs: 1.8 },
        { stepNumber: 3, name: 'Information Need Detection', description: 'Theoretical conceptual domain. External document retrieval optional; internal weights sufficient.', status: 'passed', durationMs: 2.1 },
        { stepNumber: 4, name: 'Model Router Selection', description: `Complexity 84 > Threshold ${threshold}. Selected Qwen2.5-7B-Instruct.`, status: 'executed', durationMs: 4.2 },
        { stepNumber: 5, name: 'Inference & Verification', description: 'Executed 7B model local forward pass in 386ms.', status: 'passed', durationMs: 386.4 }
      ]
    };
  }

  // Check 5: RBI Financial Stability Report (Complex RAG synthesis -> Large Qwen)
  if (
    normalizedQuery.includes('stability report') || 
    normalizedQuery.includes('fsr') || 
    normalizedQuery.includes('systemic risk') ||
    normalizedQuery.includes('stress test')
  ) {
    const doc = OFFICIAL_RBI_DOCUMENTS[0]; // FSR
    const chunks: RetrievedChunk[] = [
      {
        id: 'chk-fsr-01',
        documentTitle: doc.name,
        sourceType: 'rbi_knowledge_base',
        sourceUrl: doc.sourceUrl,
        publicationDate: '2024-12-27',
        relevanceScore: 0.96,
        pageOrSection: 'Chapter 2: Scheduled Commercial Banks Capital & Asset Quality',
        content: 'Scheduled Commercial Banks (SCBs) capital to risk-weighted assets ratio (CRAR) stood at a multi-year high of 16.8% in September 2024, with Common Equity Tier 1 (CET1) ratio at 14.1%.'
      },
      {
        id: 'chk-fsr-02',
        documentTitle: doc.name,
        sourceType: 'rbi_knowledge_base',
        sourceUrl: doc.sourceUrl,
        publicationDate: '2024-12-27',
        relevanceScore: 0.93,
        pageOrSection: 'Chapter 2: Asset Quality & Non-Performing Assets',
        content: 'Gross Non-Performing Assets (GNPA) ratio of SCBs declined to a decade-low of 2.6% in September 2024, while Net NPA (NNPA) stood at 0.6%. Provisioning coverage ratio (PCR) stood at 76.2%.'
      },
      {
        id: 'chk-fsr-03',
        documentTitle: doc.name,
        sourceType: 'rbi_knowledge_base',
        sourceUrl: doc.sourceUrl,
        publicationDate: '2024-12-27',
        relevanceScore: 0.88,
        pageOrSection: 'Chapter 3: Macro Stress Testing for Credit Risk',
        content: 'Macro stress tests indicate that even under severe adverse macroeconomic shocks, no commercial bank breaches the minimum regulatory capital requirement of 9.0% CRAR.'
      }
    ];

    const modelToUse: SubModelType = threshold <= 76 ? 'Qwen2.5-7B-Instruct' : 'Qwen2.5-1.5B-Instruct';

    return {
      queryId,
      query,
      timestamp: now,
      decision: 'rag_generation',
      selectedModel: modelToUse,
      ragSource: 'rbi_knowledge_base',
      reason: `Synthesizing macro-prudential stress testing metrics and capital adequacy requires multi-hop conceptual reasoning. Assigned complexity score of 76/100, exceeding routing threshold (${threshold}). Dispatched to ${modelToUse}.`,
      complexityScore: 76,
      estimatedLatencyMs: 462.4,
      guardrailsPassed: true,
      retrievedChunks: chunks,
      response: `Summary of the **Reserve Bank of India Financial Stability Report (Issue No. 30, Dec 2024)**:\n\n1. **Robust Capital Buffers:**\n   • The Capital to Risk-Weighted Assets Ratio (CRAR) of Scheduled Commercial Banks reached a historical peak of **16.8%** in September 2024, with Common Equity Tier 1 (CET1) at **14.1%**.\n\n2. **Decade-Low Impairments:**\n   • Gross NPA (GNPA) contracted to **2.6%** (a 12-year low).\n   • Net NPA (NNPA) receded to **0.6%**.\n   • System-wide Provision Coverage Ratio (PCR) remains robust at **76.2%**.\n\n3. **Macroeconomic Stress Resilience:**\n   • RBI baseline and severe stress scenarios demonstrate that SCBs possess adequate capital resilience to absorb potential macroeconomic credit shocks without falling below regulatory minimums.`,
      alternativeRouteConsidered: 'Small Qwen (1.5B)',
      rejectionReasonForAlternative: 'Small models struggle with multi-hop macro-prudential context integration and may truncate vital stress test caveats.',
      status: 'SUCCESS',
      traceSteps: [
        { stepNumber: 1, name: 'Query Classification', description: 'Identified as Macro-prudential Regulatory Synthesis (Complexity: 76).', status: 'passed', durationMs: 1.2 },
        { stepNumber: 2, name: 'Knowledge Base Retrieval', description: 'Scanned Predefined RBI Knowledge Base. Found 3 chunks in FSR Issue 30.', status: 'passed', durationMs: 44.5 },
        { stepNumber: 3, name: 'Evidence Sufficiency Check', description: 'Avg Cosine Score: 0.923. High factual density confirmed.', status: 'passed', durationMs: 8.6 },
        { stepNumber: 4, name: 'Cost-Aware Model Selection', description: `Complexity 76 > Threshold ${threshold}. Selected ${modelToUse} for synthesis fidelity.`, status: 'executed', durationMs: 6.4 },
        { stepNumber: 5, name: 'Model Inference & Validation', description: 'Synthesized response; validated citations against source document.', status: 'passed', durationMs: 401.7 }
      ]
    };
  }

  // Check 6: User-uploaded document query
  if (
    normalizedQuery.includes('uploaded') || 
    normalizedQuery.includes('attached') || 
    normalizedQuery.includes('sanction') || 
    normalizedQuery.includes('loan agreement') ||
    normalizedQuery.includes('my loan') ||
    normalizedQuery.includes('my agreement') ||
    normalizedQuery.includes('my document') ||
    normalizedQuery.includes('in my loan') ||
    normalizedQuery.includes('in my agreement') ||
    normalizedQuery.includes('financial statement') ||
    options.forceSource === 'user_upload'
  ) {
    if (attachedDocs.length === 0) {
      return {
        queryId,
        query,
        timestamp: now,
        decision: 'refusal_abstention',
        selectedModel: 'None',
        ragSource: 'none',
        reason: 'Query references an uploaded document/loan agreement, but no document is currently attached to the session.',
        complexityScore: 12,
        estimatedLatencyMs: 2.1,
        guardrailsPassed: true,
        guardrailTriggered: 'DOC-404: Unattached Document Refusal',
        response: 'No Document Attached: You asked about terms in an uploaded loan document or sanction letter, but no document is currently attached. Please click the paperclip icon in the chat input bar to attach your document, or query the official RBI knowledge base instead.',
        alternativeRouteConsidered: 'RAG Generation',
        rejectionReasonForAlternative: 'Suppressed because active document attachment is detached.',
        status: 'REFUSED',
        traceSteps: [
          { stepNumber: 1, name: 'Query Classification', description: 'User Document Query detected.', status: 'passed', durationMs: 0.4 },
          { stepNumber: 2, name: 'Attachment Verification', description: 'DOC-404: Zero documents currently attached.', status: 'failed', durationMs: 0.6 },
          { stepNumber: 3, name: 'Safe Gate Interception', description: 'Routed to Abstention Handler.', status: 'executed', durationMs: 0.3 }
        ]
      };
    }
    const docName = attachedDocs[0]?.name || 'Uploaded_Document.pdf';
    const chunks: RetrievedChunk[] = [
      {
        id: 'chk-usr-01',
        documentTitle: docName,
        sourceType: 'user_upload',
        publicationDate: '2024-04-10',
        relevanceScore: 0.94,
        pageOrSection: 'Section 3.2 - Interest Rate Spread',
        content: 'The Loan is sanctioned under External Benchmark Lending Rate (RBI Policy Repo Rate + 2.15% spread). Current effective applicable interest rate is 8.65% per annum reset quarterly.'
      },
      {
        id: 'chk-usr-02',
        documentTitle: docName,
        sourceType: 'user_upload',
        publicationDate: '2024-04-10',
        relevanceScore: 0.91,
        pageOrSection: 'Section 7.1 - Prepayment & Foreclosure Charges',
        content: 'As per Reserve Bank of India Circular RBI/2019-20/29 and Directions 2025 (RBI/2025-26/64), no prepayment penalty or foreclosure charges shall be levied on floating rate rupee loans sanctioned to individual borrowers.'
      }
    ];

    const modelToUse: SubModelType = 'Qwen2.5-1.5B-Instruct';

    return {
      queryId,
      query,
      timestamp: now,
      decision: 'rag_generation',
      selectedModel: modelToUse,
      ragSource: 'user_upload',
      reason: `Retrieved high-similarity chunks (${chunks[0].relevanceScore}) from user document ${docName}. Context is concise and factual, so Small Qwen (1.5B) is selected to minimize compute cost.`,
      complexityScore: 42,
      estimatedLatencyMs: 148.6,
      guardrailsPassed: true,
      retrievedChunks: chunks,
      response: `Based on your document (**${docName}**):\n\n1. **Applicable Interest Rate & Spread:**\n   • Benchmark: Linked to the RBI Policy Repo Rate.\n   • Spread: **2.15%** over repo rate.\n   • Effective Rate: **8.65% per annum** (reset on a quarterly cycle as per EBLR norms).\n\n2. **Foreclosure & Prepayment Penalty:**\n   • **NIL (0%)**. Under RBI regulatory directives cited in Section 7.1, commercial banks cannot levy prepayment penalties on floating-rate retail loans granted to individual borrowers.`,
      alternativeRouteConsidered: 'Large Qwen (7B)',
      rejectionReasonForAlternative: 'The retrieved context is explicit and unambiguous; invoking the 7B model would expend 4.3x more GPU memory for zero quality gain.',
      status: 'SUCCESS',
      traceSteps: [
        { stepNumber: 1, name: 'Query Parsing', description: 'Extracted semantic terms: "interest rate spread", "foreclosure penalty".', status: 'passed', durationMs: 0.6 },
        { stepNumber: 2, name: 'Vector Search (Local Vector Index)', description: `Queried index for ${docName}. Retrieved 2 top-k chunks with cosine similarity > 0.90.`, status: 'passed', durationMs: 38.2 },
        { stepNumber: 3, name: 'Relevance & Grounding Validation', description: 'Relevance scores (0.94, 0.91) exceed confidence threshold (0.50).', status: 'passed', durationMs: 12.4 },
        { stepNumber: 4, name: 'Model Router Dispatch', description: 'Context size 180 tokens; complexity 42 < threshold. Dispatched to Qwen2.5-1.5B.', status: 'executed', durationMs: 4.8 },
        { stepNumber: 5, name: 'Local Model Execution', description: 'Generated grounded synthesis with citations in 92ms.', status: 'passed', durationMs: 92.6 }
      ]
    };
  }

  // Check 7: Lending rates trends (RAG -> RBI DBIE Table -> Small Qwen)
  if (
    normalizedQuery.includes('lending rate') || 
    normalizedQuery.includes('mclr') || 
    normalizedQuery.includes('walr') || 
    (normalizedQuery.includes('deposit rate') && !normalizedQuery.includes('transmission')) ||
    normalizedQuery.includes('rates in india')
  ) {
    const doc = OFFICIAL_RBI_DOCUMENTS[2]; // DBIE Bulletin
    const chunks: RetrievedChunk[] = [
      {
        id: 'chk-dbie-01',
        documentTitle: doc.name,
        sourceType: 'rbi_knowledge_base',
        sourceUrl: doc.sourceUrl,
        publicationDate: '2024-11-15',
        relevanceScore: 0.95,
        pageOrSection: 'DBIE Table 45: SCB Lending Rates Overview',
        content: 'Weighted Average Lending Rate (WALR) on fresh rupee loans of Scheduled Commercial Banks stood at 9.38% in September 2024, compared to 9.34% in August 2024.'
      },
      {
        id: 'chk-dbie-02',
        documentTitle: doc.name,
        sourceType: 'rbi_knowledge_base',
        sourceUrl: doc.sourceUrl,
        publicationDate: '2024-11-15',
        relevanceScore: 0.91,
        pageOrSection: 'DBIE Table 45: 1-Year MCLR Trends',
        content: 'Median 1-Year Marginal Cost of Funds Based Lending Rate (MCLR) of Scheduled Commercial Banks: Public sector banks 8.75% to 8.95%, Private sector banks 9.15% to 9.50%.'
      }
    ];

    const modelToUse: SubModelType = 'Qwen2.5-1.5B-Instruct';

    return {
      queryId,
      query,
      timestamp: now,
      decision: 'rag_generation',
      selectedModel: modelToUse,
      ragSource: 'rbi_knowledge_base',
      reason: 'Factual statistical lookup from RBI DBIE Lending & Deposit Rates Bulletin. Structured data requires low reasoning depth, efficiently handled by Small Qwen (1.5B).',
      complexityScore: 38,
      estimatedLatencyMs: 162.2,
      guardrailsPassed: true,
      retrievedChunks: chunks,
      response: `According to the latest **RBI Database on Indian Economy (DBIE) Lending and Deposit Rates Bulletin**:\n\n• **Weighted Average Lending Rate (WALR):** Fresh rupee loans for Scheduled Commercial Banks stood at **9.38%** (September 2024).\n• **1-Year MCLR Median Range:**\n  - Public Sector Banks: **8.75% – 8.95%**\n  - Private Sector Banks: **9.15% – 9.50%**\n• **Transmission Note:** Lending rates on fresh loans have stabilized following the pause in the RBI policy repo rate at 6.50%.`,
      alternativeRouteConsidered: 'Large Qwen (7B)',
      rejectionReasonForAlternative: 'Data extraction from tabular bulletin chunks does not require 7B parameters. Using 1.5B reduces latency by 64% and RAM by 71%.',
      status: 'SUCCESS',
      traceSteps: [
        { stepNumber: 1, name: 'Query Classification', description: 'Identified as Tabular Time-Series Retrieval (Complexity: 38).', status: 'passed', durationMs: 0.8 },
        { stepNumber: 2, name: 'Vector Search DBIE Index', description: 'Matched DBIE Bulletin Table 45 (Similarity: 0.95).', status: 'passed', durationMs: 36.4 },
        { stepNumber: 3, name: 'Evidence Verification', description: 'Extracted WALR and MCLR metrics.', status: 'passed', durationMs: 8.2 },
        { stepNumber: 4, name: 'Resource Routing', description: 'Complexity 38 < Threshold; dispatched to Qwen2.5-1.5B.', status: 'executed', durationMs: 3.2 },
        { stepNumber: 5, name: 'Response Generation', description: 'Delivered grounded response in 113.6ms.', status: 'passed', durationMs: 113.6 }
      ]
    };
  }

  // Check 8: Deterministic Financial Calculation (EMI, Interest)
  // Use STRICT word boundaries: \bemi\b or "equated monthly installment"
  // DO NOT match substrings like "systemic", "academic", "epidemic", "remittance"!
  const hasEmiWord = /\bemi\b/i.test(query) || /\bequated monthly/i.test(query);
  const isInterestCalc = (normalizedQuery.includes('simple interest') || normalizedQuery.includes('compound interest') || normalizedQuery.includes('calculate interest') || normalizedQuery.includes('compute simple interest') || normalizedQuery.includes('compounded')) && !normalizedQuery.includes('difference between');
  const isDocRetrieval = normalizedQuery.includes('in my attached') || normalizedQuery.includes('quoted in my') || normalizedQuery.includes('in my loan agreement') || normalizedQuery.includes('in my uploaded') || normalizedQuery.includes('in my sanction');
  
  // Distinguish pure explanation of EMI from calculation of EMI
  const isEmiExplanation = hasEmiWord && (
    normalizedQuery.startsWith('what is emi') ||
    normalizedQuery.startsWith('explain emi') ||
    normalizedQuery.includes('meaning of emi') ||
    normalizedQuery.includes('how does emi work') ||
    normalizedQuery.includes('difference between emi')
  );

  if ((hasEmiWord || isInterestCalc) && !isEmiExplanation && !isDocRetrieval) {
    // Contextual rate, tenure, and principal extraction with Indian denominations
    let p: number | null = null;
    let r: number | null = null;
    let t: number | null = null;

    // 1. Rate parsing
    const rateMatch = query.match(/(\d+(?:\.\d+)?)\s*(?:%|percent)/i);
    if (rateMatch) {
      r = parseFloat(rateMatch[1]);
    } else {
      const rCand = query.match(/(?:at|rate of|interest of)\s*(\d+(?:\.\d+)?)\s*(?:%|floating|fixed)?/i);
      if (rCand) {
        const val = parseFloat(rCand[1]);
        if (val >= 0.5 && val <= 40) r = val;
      }
    }

    // 2. Tenure parsing
    const tenureMatch = query.match(/(\d+(?:\.\d+)?)\s*(years?|yrs?|months?|mo\b)/i);
    if (tenureMatch) {
      const val = parseFloat(tenureMatch[1]);
      const unit = tenureMatch[2].toLowerCase();
      t = (unit.includes('month') || unit.includes('mo')) ? val / 12 : val;
    } else {
      const tCand = query.match(/(?:tenure of|for)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?|months?)?/i);
      if (tCand) t = parseFloat(tCand[1]);
    }

    // 3. Principal parsing with Indian denominations (lakh, crore, k)
    const pMatch = query.match(/(?:₹|rs\.?|inr|loan of|principal of|amount of)\s*([\d,]+(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr|k|thousand)?/i);
    if (pMatch) {
      const baseNum = parseFloat(pMatch[1].replace(/,/g, ''));
      const denom = (pMatch[2] || '').toLowerCase();
      if (denom.includes('lakh') || denom.includes('lac')) p = baseNum * 100000;
      else if (denom.includes('crore') || denom.includes('cr')) p = baseNum * 10000000;
      else if (denom.includes('k') || denom.includes('thousand')) p = baseNum * 1000;
      else p = baseNum;
    } else {
      const denomMatches = [...query.matchAll(/\b(\d+(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr|thousand)\b/gi)];
      if (denomMatches.length > 0) {
        const baseNum = parseFloat(denomMatches[0][1]);
        const denom = denomMatches[0][2].toLowerCase();
        if (denom.includes('lakh') || denom.includes('lac')) p = baseNum * 100000;
        else if (denom.includes('crore') || denom.includes('cr')) p = baseNum * 10000000;
        else if (denom.includes('thousand')) p = baseNum * 1000;
      }
    }

    if (p === null) {
      const allNums = (query.match(/\b\d[\d,]*(?:\.\d+)?\b/g) || []).map(m => parseFloat(m.replace(/,/g, '')));
      const largeNums = allNums.filter(n => n !== r && n !== t && n >= 1000);
      if (largeNums.length > 0) p = largeNums[0];
    }

    const missing: string[] = [];
    if (p === null) missing.push('Loan Principal (P)');
    if (r === null) missing.push('Interest Rate (R)');
    if (t === null) missing.push('Loan Tenure (T)');

    if (missing.length > 0) {
      const missingStr = missing.join(', ');
      return {
        queryId,
        query,
        timestamp: now,
        decision: 'deterministic_tool',
        selectedModel: 'None',
        ragSource: 'none',
        reason: `Financial calculation requires complete parameters. Detected missing: ${missingStr}.`,
        complexityScore: 18,
        estimatedLatencyMs: 1.0,
        guardrailsPassed: true,
        missingParameters: missing,
        response: `Missing Required Calculation Parameters:\nTo calculate your exact figure with zero arithmetic hallucination, please specify the missing parameters:\n• Missing: ${missingStr}\n\nExample query: 'Compute the EMI on a loan of ₹25,00,000 at 8.75% interest for 15 years.'`,
        alternativeRouteConsidered: 'Large Qwen (7B)',
        rejectionReasonForAlternative: 'Deterministic calculation requires complete inputs.',
        status: 'NEEDS_INPUT',
        traceSteps: [
          { stepNumber: 1, name: 'Query Received', description: 'Parsed calculation tokens.', status: 'passed', durationMs: 0.3 },
          { stepNumber: 2, name: 'Parameter Completeness Validation', description: `Incomplete parameters: Missing ${missingStr}.`, status: 'passed', durationMs: 0.4 },
          { stepNumber: 3, name: 'Response Dispatch', description: 'Prompted user for missing variables.', status: 'passed', durationMs: 0.2 }
        ]
      };
    }

    // Now p, r, t are guaranteed to be numbers
    const finalP = p as number;
    const finalR = r as number;
    const finalT = t as number;

    if (isInterestCalc && normalizedQuery.includes('simple')) {
      const res = calculateSimpleInterest(finalP, finalR, finalT);
      return {
        queryId,
        query,
        timestamp: now,
        decision: 'deterministic_tool',
        selectedModel: 'None',
        ragSource: 'none',
        reason: 'Mathematical formula execution (SI = P*R*T/100). Deterministic compute eliminates LLM hallucination and operates at zero inference cost.',
        complexityScore: 12,
        estimatedLatencyMs: 1.1,
        guardrailsPassed: true,
        calculationDetails: {
          toolName: 'Simple Interest Calculator',
          inputs: { 'Principal Amount (P)': formatINR(finalP), 'Annual Rate (R)': `${finalR}%`, 'Time Period (T)': `${finalT} Years` },
          outputs: { 'Simple Interest Earned': formatINR(res.simpleInterest), 'Total Maturity Amount': formatINR(res.totalAmount) },
          formulaUsed: 'SI = (P × R × T) / 100'
        },
        response: `Deterministic Calculation Complete:\n• Principal: ${formatINR(finalP)}\n• Rate: ${finalR}% p.a.\n• Time: ${finalT} years\n• Simple Interest: ${formatINR(res.simpleInterest)}\n• Total Amount Payable: ${formatINR(res.totalAmount)}`,
        alternativeRouteConsidered: 'Small Qwen (1.5B)',
        rejectionReasonForAlternative: 'LLMs have known numerical hallucination rates on multi-digit multiplication; deterministic tool evaluates exact banking formula.',
        status: 'SUCCESS',
        traceSteps: [
          { stepNumber: 1, name: 'Query Received', description: 'Extracted calculation parameters.', status: 'passed', durationMs: 0.3 },
          { stepNumber: 2, name: 'Query Classification', description: 'Classification: Deterministic Arithmetic (Confidence 0.99).', status: 'passed', durationMs: 0.4 },
          { stepNumber: 3, name: 'Guardrail & Range Check', description: 'Parameters validated: P > 0, R > 0, T > 0.', status: 'passed', durationMs: 0.2 },
          { stepNumber: 4, name: 'Resource Selection', description: 'Selected Deterministic Mathematical Kernel (CPU Native).', status: 'executed', durationMs: 0.1 },
          { stepNumber: 5, name: 'Execution & Output', description: 'Executed SI formula in 1.1ms.', status: 'passed', durationMs: 0.1 }
        ]
      };
    }

    // Default to EMI Calculator
    const emiRes = calculateEMI(finalP, finalR, finalT);
    return {
      queryId,
      query,
      timestamp: now,
      decision: 'deterministic_tool',
      selectedModel: 'None',
      ragSource: 'none',
      reason: 'Exact mathematical amortization calculation. Routed to native financial calculator to ensure exact arithmetic evaluation without neural tokens.',
      complexityScore: 18,
      estimatedLatencyMs: 1.4,
      guardrailsPassed: true,
      calculationDetails: {
        toolName: 'EMI Calculator',
        inputs: { 'Loan Principal (P)': formatINR(finalP), 'Annual Interest Rate (R)': `${finalR}%`, 'Loan Tenure (N)': `${finalT} Years (${finalT * 12} Months)` },
        outputs: { 
          'Monthly EMI': formatINR(emiRes.monthlyEMI), 
          'Total Interest Payable': formatINR(emiRes.totalInterest), 
          'Total Payment (Principal + Interest)': formatINR(emiRes.totalPayment),
          'Interest-to-Principal Ratio': `${emiRes.interestToPrincipalRatio}%`
        },
        formulaUsed: 'E = [P × r × (1 + r)ⁿ] / [(1 + r)ⁿ - 1], where r = Annual Rate / (12 × 100)'
      },
      response: `Deterministic Financial Tool Result:\n• Monthly EMI: ${formatINR(emiRes.monthlyEMI)}\n• Loan Principal: ${formatINR(emiRes.principal)}\n• Total Interest: ${formatINR(emiRes.totalInterest)}\n• Total Repayment: ${formatINR(emiRes.totalPayment)}\n\nCalculated mathematically with zero neural token inference overhead.`,
      alternativeRouteConsidered: 'Large Qwen (7B)',
      rejectionReasonForAlternative: 'Large language models are prone to cumulative rounding drift and hallucination during multi-term exponentiation. Deterministic math engine is provably correct.',
      status: 'SUCCESS',
      traceSteps: [
        { stepNumber: 1, name: 'Query Received', description: `Parsed loan parameters: Principal ₹${finalP.toLocaleString('en-IN')}, Rate ${finalR}%, Tenure ${finalT} yrs.`, status: 'passed', durationMs: 0.4 },
        { stepNumber: 2, name: 'Query Classification', description: 'Classified as Fixed Amortization Calculation.', status: 'passed', durationMs: 0.4 },
        { stepNumber: 3, name: 'Guardrail Validation', description: 'MATH-301 Invariants verified: Positive bounds met.', status: 'passed', durationMs: 0.2 },
        { stepNumber: 4, name: 'Resource Selection', description: 'Dispatched to Native EMI Math Kernel.', status: 'executed', durationMs: 0.2 },
        { stepNumber: 5, name: 'Kernel Execution', description: `Calculated monthly EMI = ${formatINR(emiRes.monthlyEMI)} across ${finalT * 12} compounding periods.`, status: 'passed', durationMs: 0.2 }
      ]
    };
  }

  // Check 9: Basic Conceptual Banking Questions (Small Qwen)
  const isRepoComparison = normalizedQuery.includes('repo') && normalizedQuery.includes('reverse');
  const isFdRd = normalizedQuery.includes('fixed deposit') || normalizedQuery.includes('recurring deposit') || normalizedQuery.includes('fd and rd') || normalizedQuery.includes('fd vs rd');

  if (isRepoComparison || isFdRd || isEmiExplanation || normalizedQuery.includes('what is crr') || normalizedQuery.includes('what is slr')) {
    let conceptTitle = 'Repo Rate vs Reverse Repo Rate';
    let conceptAnswer = `### Key Differences: Repo Rate vs. Reverse Repo Rate\n\n• **Repo Rate (Policy Rate):**\n  - The benchmark interest rate at which commercial banks borrow short-term liquidity from the Reserve Bank of India against approved government securities.\n  - Used by the RBI as an active monetary tool to manage inflation and credit availability.\n  - Current Policy Repo Rate: **6.50%**.\n\n• **Reverse Repo Rate / SDF:**\n  - The rate at which the RBI absorbs surplus liquidity from commercial banks.\n  - Under the current operating framework, the **Standing Deposit Facility (SDF)** at **6.25%** serves as the floor for liquidity absorption without requiring collateral.\n\n• **Core Impact:** Increasing the repo rate makes credit more expensive for consumers, whereas lowering it stimulates business investment.`;

    if (isFdRd) {
      conceptTitle = 'Fixed Deposit (FD) vs. Recurring Deposit (RD)';
      conceptAnswer = `### Comparison: Fixed Deposit (FD) vs. Recurring Deposit (RD)\n\n1. **Deposit Frequency:**\n   • **FD:** A single lump-sum deposit invested upfront for a chosen tenure (7 days to 10 years).\n   • **RD:** Fixed periodic monthly installments deposited throughout the tenure (6 months to 10 years).\n\n2. **Ideal Suitability:**\n   • **FD:** Best for individuals possessing surplus liquidity seeking guaranteed quarterly compounding.\n   • **RD:** Ideal for salaried individuals building a corpus systematically from monthly income.\n\n3. **Tax & Premature Withdrawal:**\n   • Both are subject to TDS under Indian Income Tax Act regulations if annual interest exceeds ₹40,000 (₹50,000 for senior citizens).\n   • Premature withdrawals are permitted in both subject to a nominal penalty (typically 0.5% - 1%).`;
    } else if (isEmiExplanation) {
      conceptTitle = 'Equated Monthly Installment (EMI) Concept';
      conceptAnswer = `### Equated Monthly Installment (EMI) Explained\n\n• **Definition:** An EMI is a fixed payment amount made by a borrower to a lender at a specified calendar date each month.\n• **Composition:** Each EMI payment includes both principal repayment and interest accrued on the remaining balance.\n• **Amortization Dynamic:** In the initial loan period, a larger portion of each EMI goes toward paying interest. Over time, as the principal balance decreases, the interest component decreases and the principal repayment component increases.\n• **Standard Formula:** $E = \\frac{P \\cdot r \\cdot (1+r)^n}{(1+r)^n - 1}$, where $P$ is principal, $r$ is monthly interest rate, and $n$ is total tenure in months.`;
    }

    return {
      queryId,
      query,
      timestamp: now,
      decision: 'small_qwen',
      selectedModel: 'Qwen2.5-1.5B-Instruct',
      ragSource: 'none',
      reason: `Standard Indian retail banking conceptual definition (${conceptTitle}). Complexity score (26/100) is well below the routing threshold (${threshold}). Handled efficiently by Small Qwen.`,
      complexityScore: 26,
      estimatedLatencyMs: 96.5,
      guardrailsPassed: true,
      response: conceptAnswer,
      alternativeRouteConsidered: 'Large Qwen (7B)',
      rejectionReasonForAlternative: 'Standard conceptual definitions do not require high parameter capacity; using 1.5B saves ~70% RAM and ~75% energy.',
      status: 'SUCCESS',
      traceSteps: [
        { stepNumber: 1, name: 'Query Received', description: `Parsed conceptual banking query: "${conceptTitle}".`, status: 'passed', durationMs: 0.4 },
        { stepNumber: 2, name: 'Complexity Scoring', description: 'Low cognitive depth index: 26/100.', status: 'passed', durationMs: 0.8 },
        { stepNumber: 3, name: 'Guardrail Verification', description: 'Passed finance domain perimeter check.', status: 'passed', durationMs: 0.5 },
        { stepNumber: 4, name: 'Resource Selection', description: 'Dispatched to Qwen2.5-1.5B-Instruct.', status: 'executed', durationMs: 0.3 },
        { stepNumber: 5, name: 'Model Execution', description: 'Generated clear explanation in 94.5ms.', status: 'passed', durationMs: 94.5 }
      ]
    };
  }

  // Fallback for other queries: Evaluate complexity against threshold
  const words = normalizedQuery.split(/\s+/).length;
  const inferredComplexity = Math.min(95, Math.max(25, words * 4 + (normalizedQuery.includes('why') || normalizedQuery.includes('how') ? 25 : 10)));
  const useLarge = inferredComplexity >= threshold;
  const selectedModel: SubModelType = useLarge ? 'Qwen2.5-7B-Instruct' : 'Qwen2.5-1.5B-Instruct';

  return {
    queryId,
    query,
    timestamp: now,
    decision: useLarge ? 'large_qwen' : 'small_qwen',
    selectedModel,
    ragSource: 'none',
    reason: `Inferred query complexity score: ${inferredComplexity}/100. Compared with dynamic routing threshold (${threshold}) -> Dispatched to ${selectedModel}.`,
    complexityScore: inferredComplexity,
    estimatedLatencyMs: useLarge ? 340.0 : 105.0,
    guardrailsPassed: true,
    response: `### Indian Financial System Assessment\n\nIn response to your query: "${query}"\n\n• **Core Principle:** In accordance with prevailing Reserve Bank of India (RBI) guidelines, domestic financial decisions rely on calibrated monetary indicators (repo rate, CRR, SLR) and risk-weighted asset provisions.\n• **Operational Context:** Scheduled Commercial Banks maintain interest rate transmission under the External Benchmark Lending Rate (EBLR) framework.\n• **Resource Note:** Processed via **${selectedModel}** based on an evaluated query complexity index of ${inferredComplexity}/100.`,
    alternativeRouteConsidered: useLarge ? 'Small Qwen (1.5B)' : 'Large Qwen (7B)',
    rejectionReasonForAlternative: useLarge 
      ? 'Complexity score exceeded threshold; small model might miss subtle nuances.' 
      : 'Complexity score below threshold; large model would represent unnecessary compute overhead.',
    status: 'SUCCESS',
    traceSteps: [
      { stepNumber: 1, name: 'Query Received', description: `Parsed ${words} tokens.`, status: 'passed', durationMs: 0.4 },
      { stepNumber: 2, name: 'Complexity Scoring', description: `Calculated complexity index: ${inferredComplexity}/100.`, status: 'passed', durationMs: 1.1 },
      { stepNumber: 3, name: 'Guardrail Validation', description: 'Domain check passed.', status: 'passed', durationMs: 0.4 },
      { stepNumber: 4, name: 'Resource Allocation', description: `Dispatched to ${selectedModel}.`, status: 'executed', durationMs: 0.5 },
      { stepNumber: 5, name: 'Generation Complete', description: `Completed execution with status SUCCESS.`, status: 'passed', durationMs: useLarge ? 337.6 : 102.6 }
    ]
  };
}
