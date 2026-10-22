const PRIMARY_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

async function smartFetch(path: string, options?: RequestInit): Promise<Response> {
  try {
    const res = await fetch(`${PRIMARY_URL}${path}`, options);
    if (res.ok) return res;
    // If not OK, read error
    const errText = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${errText || res.statusText}`);
  } catch (err: any) {
    // If PRIMARY_URL failed due to network / CORS, attempt relative path proxy
    if (PRIMARY_URL !== "") {
      try {
        const res2 = await fetch(path, options);
        if (res2.ok) return res2;
      } catch (err2) {
        // Fall through to throw original
      }
    }
    throw new Error(
      `Không thể kết nối đến Backend FastAPI tại ${PRIMARY_URL}. Hãy chắc chắn rằng bạn đã khởi động backend bằng lệnh: .\\run.ps1 api`
    );
  }
}

export interface MarketPriceRecord {
  session_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  sma_20: number;
  sma_50: number;
  rsi_14: number;
  macd: number;
}

export interface MarketPricesResponse {
  symbol: string;
  price_unit: string;
  source: string;
  total_bars: number;
  audit: any;
  data: MarketPriceRecord[];
}

export interface AgentMemo {
  agent_name: string;
  as_of_time: string;
  action: "BUY" | "SELL" | "HOLD";
  confidence: number;
  summary: string;
  key_metrics: Record<string, any>;
  evidence_timestamps: string[];
}

export interface AgentDecisionResponse {
  symbol: string;
  as_of_time: string;
  final_action: "BUY" | "SELL" | "HOLD";
  confidence: number;
  rationale: string;
  audit_passed: boolean;
  audit_notes: string;
  memos: AgentMemo[];
  audit_record: any;
}

export interface StrategyMetrics {
  total_return: number;
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown: number;
  calmar_ratio: number;
  trades_count: number;
  final_equity: number;
}

export interface BacktestStrategyOutput {
  strategy_name: string;
  metrics: StrategyMetrics;
  dates: string[];
  equity: number[];
}

export interface BacktestResponse {
  symbol: string;
  initial_cash: number;
  fee_rate: number;
  strategies: Record<string, BacktestStrategyOutput>;
}

export interface AblationRow {
  "Mô hình / Biến thể": string;
  "Lợi suất tổng": string;
  "Sharpe Ratio": string;
  "Max Drawdown": string;
  "Tỷ lệ vi phạm thời gian": string;
  "Độ tin cậy bằng chứng": string;
  "Đánh giá học thuật": string;
}

export interface AblationResponse {
  symbol: string;
  results: AblationRow[];
}

export async function fetchHealth() {
  const res = await smartFetch("/api/v1/health");
  return res.json();
}

export async function fetchMarketPrices(
  symbol: string,
  startDate: string,
  endDate: string,
  asOfDate?: string
): Promise<MarketPricesResponse> {
  const params = new URLSearchParams({
    symbol,
    start_date: startDate,
    end_date: endDate,
  });
  if (asOfDate) {
    params.append("as_of_date", asOfDate);
  }
  const res = await smartFetch(`/api/v1/market/prices?${params.toString()}`);
  return res.json();
}

export async function fetchAgentDecision(
  symbol: string,
  asOfTime: string,
  startDate: string
): Promise<AgentDecisionResponse> {
  const res = await smartFetch("/api/v1/agent/decision", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      symbol,
      as_of_time: asOfTime,
      start_date: startDate,
    }),
  });
  return res.json();
}

export async function runBacktest(
  symbol: string,
  startDate: string,
  endDate: string,
  asOfDate?: string,
  initialCash = 100000000,
  feeRate = 0.0015,
  compareVnindex = true
): Promise<BacktestResponse> {
  const res = await smartFetch("/api/v1/backtest/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      symbol,
      start_date: startDate,
      end_date: endDate,
      as_of_date: asOfDate,
      initial_cash: initialCash,
      fee_rate: feeRate,
      compare_vnindex: compareVnindex,
    }),
  });
  return res.json();
}

export async function runAblation(
  symbol: string,
  startDate: string,
  endDate: string,
  initialCash = 100000000,
  feeRate = 0.0015
): Promise<AblationResponse> {
  const res = await smartFetch("/api/v1/ablation/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      symbol,
      start_date: startDate,
      end_date: endDate,
      initial_cash: initialCash,
      fee_rate: feeRate,
    }),
  });
  return res.json();
}
