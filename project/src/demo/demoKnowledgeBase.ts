import { DocumentItem } from '../types/routing';

export const OFFICIAL_RBI_DOCUMENTS: DocumentItem[] = [
  {
    id: 'rbi-doc-001',
    name: 'RBI Financial Stability Report (FSR) - Issue No. 30',
    type: 'PDF',
    sizeKB: 4820,
    uploadDate: '2024-12-27',
    sourceType: 'rbi_knowledge_base',
    institution: 'Reserve Bank of India',
    category: 'Financial Stability',
    chunksCount: 142,
    indexingStatus: 'INDEXED',
    sourceUrl: 'https://www.rbi.org.in/Scripts/FsReports.aspx',
    previewText: 'The Financial Stability Report (December 2024) reflects the collective assessment of the Sub-Committee of the Financial Stability and Development Council (FSDC) on risks to financial stability. The Indian economy and the domestic financial system remain robust and resilient, supported by strong macroeconomic fundamentals, healthy bank balance sheets, and resilient corporate performance.',
    sampleChunks: [
      'Scheduled Commercial Banks (SCBs) capital to risk-weighted assets ratio (CRAR) stood at a multi-year high of 16.8% in September 2024, with Common Equity Tier 1 (CET1) ratio at 14.1%.',
      'The Gross Non-Performing Assets (GNPA) ratio of SCBs continued its downward trajectory, declining to a decade-low of 2.6% in September 2024, while Net NPA (NNPA) stood at 0.6%.',
      'Macro stress tests for credit risk indicate that SCBs are well-capitalised and capable of absorbing macroeconomic shocks even under severe stress scenarios without capital infusion.'
    ]
  },
  {
    id: 'rbi-doc-002',
    name: 'Monetary Policy Committee (MPC) Statement - Resolution Dec 2024',
    type: 'PDF',
    sizeKB: 840,
    uploadDate: '2024-12-06',
    sourceType: 'rbi_knowledge_base',
    institution: 'Reserve Bank of India',
    category: 'Monetary Policy',
    chunksCount: 38,
    indexingStatus: 'INDEXED',
    sourceUrl: 'https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx',
    previewText: 'On the basis of an assessment of the current and evolving macroeconomic situation, the Monetary Policy Committee (MPC) at its meeting decided to keep the policy repo rate under the liquidity adjustment facility (LAF) unchanged at 6.50 per cent. Consequently, the standing deposit facility (SDF) rate remains at 6.25 per cent and the marginal standing facility (MSF) rate and the Bank Rate at 6.75 per cent.',
    sampleChunks: [
      'The MPC decided by a majority of 4 to 2 to keep the policy repo rate unchanged at 6.50 per cent. The MPC also decided by a majority of 4 to 2 to maintain the neutral monetary policy stance.',
      'Headline CPI inflation surged to 6.2% in October 2024, driven by a spike in vegetable prices, before moderating. CPI inflation is projected at 4.8% for 2024-25.',
      'Real GDP growth for 2024-25 is projected at 6.6%, with domestic economic activity supported by resilient rural demand, manufacturing, and sustained government capex.'
    ]
  },
  {
    id: 'rbi-doc-003',
    name: 'DBIE Bulletin: Lending and Deposit Rates of Scheduled Commercial Banks',
    type: 'CSV',
    sizeKB: 1250,
    uploadDate: '2024-11-15',
    sourceType: 'rbi_knowledge_base',
    institution: 'RBI Database on Indian Economy (DBIE)',
    category: 'Lending Rates',
    chunksCount: 56,
    indexingStatus: 'INDEXED',
    sourceUrl: 'https://dbie.rbi.org.in/',
    previewText: 'Database on Indian Economy (DBIE) Table 45: Weighted Average Lending Rates (WALR) on fresh rupee loans and outstanding rupee loans, Marginal Cost of Funds Based Lending Rate (MCLR 1-Year), and Weighted Average Domestic Term Deposit Rates (WADTDR) across Public and Private Sector Banks.',
    sampleChunks: [
      '1-Year MCLR median of Scheduled Commercial Banks: Public sector banks 8.75% to 8.95%, Private sector banks 9.15% to 9.50% in Q3 2024-25.',
      'Weighted Average Lending Rate (WALR) on Fresh Rupee Loans of SCBs stood at 9.38% in September 2024, compared to 9.34% in August 2024.',
      'Weighted Average Domestic Term Deposit Rate (WADTDR) on fresh deposits stood at 6.52% for public sector banks and 6.88% for private sector banks.'
    ]
  },
  {
    id: 'rbi-doc-004',
    name: 'Report on Trend and Progress of Banking in India 2023-24',
    type: 'PDF',
    sizeKB: 6200,
    uploadDate: '2024-12-20',
    sourceType: 'rbi_knowledge_base',
    institution: 'Reserve Bank of India',
    category: 'Banking',
    chunksCount: 185,
    indexingStatus: 'INDEXED',
    sourceUrl: 'https://www.rbi.org.in/',
    previewText: 'Statutory publication under Section 36(2) of the Banking Regulation Act, 1949. Highlights structural developments in commercial banking, cooperative banking, and non-banking financial institutions during 2023-24 and the first half of 2024-25.',
    sampleChunks: [
      'Consolidated balance sheet of SCBs expanded by 13.9% in 2023-24, driven primarily by double-digit credit growth in retail loans and services.',
      'Return on Assets (RoA) of commercial banks improved to a twenty-year high of 1.3% in 2023-24, while Return on Equity (RoE) expanded to 13.8%.',
      'Provision Coverage Ratio (PCR) including technical write-offs increased to 76.2% at end-March 2024, reflecting elevated provisioning buffers across SCBs.'
    ]
  },
  {
    id: 'rbi-doc-005',
    name: 'Master Direction - External Benchmark Lending Rates (EBLR) Framework',
    type: 'PDF',
    sizeKB: 520,
    uploadDate: '2024-03-10',
    sourceType: 'rbi_knowledge_base',
    institution: 'Reserve Bank of India',
    category: 'Lending Rates',
    chunksCount: 24,
    indexingStatus: 'INDEXED',
    sourceUrl: 'https://www.rbi.org.in/',
    previewText: 'RBI Master Directions mandating commercial banks to link all new floating rate personal or retail loans (housing, auto, etc.) and floating rate loans to Micro and Small Enterprises to an External Benchmark.',
    sampleChunks: [
      'All commercial banks must link all floating-rate personal loans and MSME loans to one of the following: (a) RBI policy repo rate, (b) GoI 91-day Treasury Bill yield, (c) GoI 182-day Treasury Bill yield, or (d) any other benchmark published by FBIL.',
      'The interest rate under external benchmark shall be reset at least once in three months to ensure transparent monetary transmission.',
      'Banks are free to decide the spread over the external benchmark at the time of loan sanction, provided that credit risk premium can only be revised if customer credit risk profile undergoes substantial change.'
    ]
  },
  {
    id: 'rbi-doc-006',
    name: 'Money Supply and Liquidity Aggregates Bulletin (M3 Components)',
    type: 'CSV',
    sizeKB: 980,
    uploadDate: '2024-10-30',
    sourceType: 'rbi_knowledge_base',
    institution: 'RBI Database on Indian Economy (DBIE)',
    category: 'Financial Markets',
    chunksCount: 32,
    indexingStatus: 'INDEXED',
    sourceUrl: 'https://data.rbi.org.in/',
    previewText: 'Monetary aggregates data showing Currency in Circulation (CIC), Bankers Deposits with RBI, Other Deposits with RBI, Reserve Money (M0), Narrow Money (M1), and Broad Money (M3) growth trends.',
    sampleChunks: [
      'Broad money (M3) year-on-year growth stood at 10.8% as of October 2024, compared to 10.6% a year ago, supported by sustained aggregate deposit expansion.',
      'Aggregate deposits of Scheduled Commercial Banks registered a year-on-year growth of 11.5% in October 2024.',
      'Bank credit year-on-year growth stood at 14.2% as of October 2024, reflecting healthy absorption in services and retail personal loan segments.'
    ]
  }
];

export const INITIAL_USER_DOCUMENTS: DocumentItem[] = [
  {
    id: 'user-doc-001',
    name: 'HDFC_Bank_Home_Loan_Agreement_Terms_2024.pdf',
    type: 'PDF',
    sizeKB: 1420,
    uploadDate: '2025-01-12',
    sourceType: 'user_upload',
    institution: 'User Upload (HDFC Bank Customer Loan Agreement)',
    category: 'Retail Banking Contract',
    chunksCount: 42,
    indexingStatus: 'INDEXED',
    previewText: 'Loan Sanction Reference #HL-2024-88914. Borrower: Rajesh Verma. Sanctioned Principal: ₹45,00,000 at floating interest rate tied to RBI Repo Rate + Spread of 2.15% (Effective 8.65% p.a.). Tenure: 240 months. Prepayment penalty: NIL for individual floating-rate borrowers as per RBI guidelines.',
    sampleChunks: [
      'Section 3.2: The Loan is sanctioned under External Benchmark Lending Rate (Repo Rate + 2.15% spread). Current applicable interest rate is 8.65% per annum.',
      'Section 7.1: Prepayment & Foreclosure: As per Reserve Bank of India Master Circular, no prepayment penalty or foreclosure charges shall be levied on floating rate home loans sanctioned to individual borrowers.',
      'Section 9.4: Processing fees of 0.50% of the loan amount subject to a minimum of ₹3,000 and maximum of ₹10,000 plus applicable GST were deducted at disbursement.'
    ]
  },
  {
    id: 'user-doc-002',
    name: 'FY2023-24_Annual_Financial_Statement_Audit.xlsx',
    type: 'XLSX',
    sizeKB: 890,
    uploadDate: '2025-02-04',
    sourceType: 'user_upload',
    institution: 'User Upload (Corporate Audited Balance Sheet)',
    category: 'Corporate Financial Statement',
    chunksCount: 28,
    indexingStatus: 'INDEXED',
    previewText: 'Audited Financial Statements for Sunrise Agro Tech Pvt Ltd for Year Ended March 31, 2024. Revenue from Operations: ₹14.82 Cr. EBITDA: ₹2.45 Cr. Net Profit after Tax (PAT): ₹1.18 Cr. Working Capital Loan with State Bank of India: ₹3.20 Cr at 9.10% interest rate.',
    sampleChunks: [
      'Note 14 (Borrowings): Secured working capital term loan of ₹3,20,00,000 from State Bank of India, secured against hypothecation of stock-in-trade and book debts.',
      'Note 18 (Finance Costs): Total interest expense paid to Scheduled Commercial Banks was ₹31,45,200 for FY2023-24 compared to ₹26,80,000 in FY2022-23.',
      'Ratio Analysis: Current Ratio stood at 1.64. Debt-to-Equity Ratio stood at 0.72. Interest Coverage Ratio was 4.12.'
    ]
  }
];

export const APPROVED_EXTERNAL_SOURCES = [
  {
    id: 'ext-rbi-dbie',
    name: 'RBI Database on Indian Economy (DBIE)',
    authority: 'Reserve Bank of India',
    baseUrl: 'https://dbie.rbi.org.in/',
    priority: 1,
    status: 'TRUSTED_GOV',
    description: 'Primary official depository for Indian banking, monetary aggregates, lending rates, and financial time-series statistics.',
    supportedProtocols: ['REST Data API (Simulated)', 'DBIE SDMX Gateway (Simulated)', 'Official PDF/CSV Bulletin Crawler']
  },
  {
    id: 'ext-rbi-main',
    name: 'Reserve Bank of India Official Portal',
    authority: 'Central Banking Authority of India',
    baseUrl: 'https://www.rbi.org.in/',
    priority: 2,
    status: 'TRUSTED_GOV',
    description: 'Official notifications, MPC resolutions, press releases, Financial Stability Reports, and Master Directions.',
    supportedProtocols: ['Press Release Feed (Simulated)', 'FSR Document Repository']
  },
  {
    id: 'ext-finmin-goi',
    name: 'Ministry of Finance, Government of India',
    authority: 'Government of India',
    baseUrl: 'https://finmin.gov.in/',
    priority: 3,
    status: 'TRUSTED_GOV',
    description: 'Union Budget documents, Economic Survey of India, and public debt management releases.',
    supportedProtocols: ['Official Publication Feed']
  },
  {
    id: 'ext-sebi-fbil',
    name: 'Financial Benchmarks India Pvt Ltd (FBIL)',
    authority: 'Financial Benchmarks Administrator',
    baseUrl: 'https://www.fbil.org.in/',
    priority: 4,
    status: 'REGULATORY_BODY',
    description: 'Official benchmarks administrator for MIBOR, T-Bill yields, and reference rates mandated by RBI for EBLR.',
    supportedProtocols: ['Daily Benchmark Publication']
  }
];
