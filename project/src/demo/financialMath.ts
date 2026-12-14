export interface AmortizationRow {
  year: number;
  openingBalance: number;
  principalPaid: number;
  interestPaid: number;
  totalPaid: number;
  closingBalance: number;
}

export interface EMIResult {
  monthlyEMI: number;
  principal: number;
  totalInterest: number;
  totalPayment: number;
  interestToPrincipalRatio: number;
  schedule: AmortizationRow[];
  isValid: boolean;
  errorMessage?: string;
}

export function calculateEMI(principal: number, annualRatePct: number, tenureYears: number): EMIResult {
  if (principal <= 0) {
    return {
      monthlyEMI: 0,
      principal: 0,
      totalInterest: 0,
      totalPayment: 0,
      interestToPrincipalRatio: 0,
      schedule: [],
      isValid: false,
      errorMessage: 'Loan principal amount must be greater than zero.'
    };
  }

  if (annualRatePct <= 0 || annualRatePct > 100) {
    return {
      monthlyEMI: 0,
      principal: 0,
      totalInterest: 0,
      totalPayment: 0,
      interestToPrincipalRatio: 0,
      schedule: [],
      isValid: false,
      errorMessage: 'Annual interest rate must be between 0.1% and 100%.'
    };
  }

  if (tenureYears <= 0 || tenureYears > 40) {
    return {
      monthlyEMI: 0,
      principal: 0,
      totalInterest: 0,
      totalPayment: 0,
      interestToPrincipalRatio: 0,
      schedule: [],
      isValid: false,
      errorMessage: 'Loan tenure must be between 1 and 40 years.'
    };
  }

  const monthlyRate = annualRatePct / (12 * 100);
  const totalMonths = tenureYears * 12;

  // Formula: E = [P * r * (1 + r)^n] / [(1 + r)^n - 1]
  const factor = Math.pow(1 + monthlyRate, totalMonths);
  const monthlyEMI = Math.round((principal * monthlyRate * factor) / (factor - 1));
  const totalPayment = monthlyEMI * totalMonths;
  const totalInterest = totalPayment - principal;

  // Compute yearly amortization breakdown
  const schedule: AmortizationRow[] = [];
  let balance = principal;

  for (let year = 1; year <= tenureYears; year++) {
    let yearlyPrincipal = 0;
    let yearlyInterest = 0;
    const opening = balance;

    for (let month = 1; month <= 12; month++) {
      if (balance <= 0) break;
      const interestForMonth = balance * monthlyRate;
      let principalForMonth = monthlyEMI - interestForMonth;
      if (principalForMonth > balance) {
        principalForMonth = balance;
      }
      balance -= principalForMonth;
      yearlyPrincipal += principalForMonth;
      yearlyInterest += interestForMonth;
    }

    schedule.push({
      year,
      openingBalance: Math.round(opening),
      principalPaid: Math.round(yearlyPrincipal),
      interestPaid: Math.round(yearlyInterest),
      totalPaid: Math.round(yearlyPrincipal + yearlyInterest),
      closingBalance: Math.max(0, Math.round(balance))
    });
  }

  return {
    monthlyEMI,
    principal,
    totalInterest,
    totalPayment,
    interestToPrincipalRatio: parseFloat(((totalInterest / principal) * 100).toFixed(2)),
    schedule,
    isValid: true
  };
}

export interface SimpleInterestResult {
  principal: number;
  ratePct: number;
  timeYears: number;
  simpleInterest: number;
  totalAmount: number;
  isValid: boolean;
  errorMessage?: string;
}

export function calculateSimpleInterest(principal: number, ratePct: number, timeYears: number): SimpleInterestResult {
  if (principal <= 0) {
    return { principal: 0, ratePct: 0, timeYears: 0, simpleInterest: 0, totalAmount: 0, isValid: false, errorMessage: 'Principal amount must be positive.' };
  }
  if (ratePct <= 0) {
    return { principal: 0, ratePct: 0, timeYears: 0, simpleInterest: 0, totalAmount: 0, isValid: false, errorMessage: 'Interest rate must be greater than zero.' };
  }
  if (timeYears <= 0) {
    return { principal: 0, ratePct: 0, timeYears: 0, simpleInterest: 0, totalAmount: 0, isValid: false, errorMessage: 'Time period must be greater than zero.' };
  }

  // Formula: SI = (P * R * T) / 100
  const simpleInterest = Math.round((principal * ratePct * timeYears) / 100);
  const totalAmount = principal + simpleInterest;

  return {
    principal,
    ratePct,
    timeYears,
    simpleInterest,
    totalAmount,
    isValid: true
  };
}

export interface CompoundInterestResult {
  principal: number;
  ratePct: number;
  timeYears: number;
  compoundingFrequency: number; // 1 = yearly, 2 = half-yearly, 4 = quarterly, 12 = monthly
  compoundInterest: number;
  maturityAmount: number;
  schedule: { year: number; balance: number; interestEarned: number }[];
  isValid: boolean;
  errorMessage?: string;
}

export function calculateCompoundInterest(
  principal: number,
  ratePct: number,
  timeYears: number,
  compoundingFrequency: number = 4 // Default quarterly (standard Indian banking FD)
): CompoundInterestResult {
  if (principal <= 0) {
    return { principal: 0, ratePct: 0, timeYears: 0, compoundingFrequency, compoundInterest: 0, maturityAmount: 0, schedule: [], isValid: false, errorMessage: 'Principal must be positive.' };
  }
  if (ratePct <= 0) {
    return { principal: 0, ratePct: 0, timeYears: 0, compoundingFrequency, compoundInterest: 0, maturityAmount: 0, schedule: [], isValid: false, errorMessage: 'Rate must be greater than zero.' };
  }
  if (timeYears <= 0) {
    return { principal: 0, ratePct: 0, timeYears: 0, compoundingFrequency, compoundInterest: 0, maturityAmount: 0, schedule: [], isValid: false, errorMessage: 'Tenure must be greater than zero.' };
  }

  const r = ratePct / 100;
  const n = compoundingFrequency;
  const t = timeYears;

  // Formula: A = P * (1 + r/n)^(n*t)
  const maturityAmount = Math.round(principal * Math.pow(1 + r / n, n * t));
  const compoundInterest = maturityAmount - principal;

  // Yearly progression schedule
  const schedule: { year: number; balance: number; interestEarned: number }[] = [];
  let prevBalance = principal;

  for (let y = 1; y <= timeYears; y++) {
    const curBalance = Math.round(principal * Math.pow(1 + r / n, n * y));
    schedule.push({
      year: y,
      balance: curBalance,
      interestEarned: curBalance - prevBalance
    });
    prevBalance = curBalance;
  }

  return {
    principal,
    ratePct,
    timeYears,
    compoundingFrequency,
    compoundInterest,
    maturityAmount,
    schedule,
    isValid: true
  };
}

export function formatINR(amount: number): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0
  }).format(amount);
}
