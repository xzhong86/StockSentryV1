export type Stock = {
  id?: number;
  ts_code: string;
  symbol: string;
  name: string;
  market: "SSE" | "SZSE" | "BSE";
  industry?: string | null;
  sw_l1_code?: string | null;
  sw_l1_name?: string | null;
  sw_l2_code?: string | null;
  sw_l2_name?: string | null;
  sw_l3_code?: string | null;
  sw_l3_name?: string | null;
  area?: string | null;
  list_date?: string | null;
  shares_outstanding?: number | null;
  eps_ttm?: number | null;
  revenue_ttm?: number | null;
  net_income_ttm?: number | null;
  book_value_per_share?: number | null;
  dividend_per_share?: number | null;
  roe?: number | null;
  fundamentals_updated_at?: string | null;
  attention_level?: "low" | "medium" | "high";
  focus_type?: string | null;
  is_active?: boolean;
  created_at?: string;
  updated_at?: string;
};

export type StockCandidate = Stock & {
  exists: boolean;
};

export type KlinePoint = {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number | null;
  amount?: number | null;
  pct_chg?: number | null;
};

export type StockHistory = {
  stock: Stock;
  period: "daily" | "weekly" | "monthly";
  source: string;
  points: KlinePoint[];
};

export type IndustryIndexBasic = {
  ts_code: string;
  name?: string | null;
  fullname?: string | null;
  market?: string | null;
  publisher?: string | null;
  index_type?: string | null;
  category?: string | null;
  base_date?: string | null;
  base_point?: number | null;
  list_date?: string | null;
  weight_rule?: string | null;
  desc?: string | null;
  exp_date?: string | null;
};

export type IndustryIndexTrend = {
  index: IndustryIndexBasic;
  period: "weekly";
  source: string;
  points: KlinePoint[];
};

export type PriceDistributionBin = {
  index: number;
  price_start: number;
  price_end: number;
  price_mid: number;
  value: number;
  percent: number;
};

export type StockPriceDistribution = {
  stock: Stock;
  days: number;
  bins: number;
  source: string;
  trade_days: number;
  min_price?: number | null;
  max_price?: number | null;
  bin_width?: number | null;
  holding_average_cost?: number | null;
  bins_data: PriceDistributionBin[];
};

export type FinancialTrendPoint = {
  period: string;
  quarter: string;
  revenue?: number | null;
  net_profit?: number | null;
  revenue_yoy?: number | null;
  net_profit_yoy?: number | null;
  gross_margin?: number | null;
  net_margin?: number | null;
  roe?: number | null;
  operating_cashflow?: number | null;
  free_cashflow?: number | null;
  debt_to_assets?: number | null;
  cash?: number | null;
  total_liabilities?: number | null;
  total_assets?: number | null;
  equity?: number | null;
  announcement_date?: string | null;
};

export type StockFinancialTrend = {
  stock: Stock;
  source: string;
  start_period: string;
  end_period: string;
  points: FinancialTrendPoint[];
};

export type StockValuationPoint = {
  trade_date: string;
  pe_ttm?: number | null;
  pb?: number | null;
  dv_ttm?: number | null;
  pe?: number | null;
  ps?: number | null;
  dv_ratio?: number | null;
};

export type StockValuation = {
  stock: Stock;
  source: string;
  start_date: string;
  end_date: string;
  points: StockValuationPoint[];
};

export type StockQuote = {
  price?: number | null;
  change?: number | null;
  change_percent?: number | null;
  previous_close?: number | null;
  open?: number | null;
  day_high?: number | null;
  day_low?: number | null;
  volume?: number | null;
  amount?: number | null;
  fifty_two_week_high?: number | null;
  fifty_two_week_low?: number | null;
  trade_date?: string | null;
  source: string;
};

export type StockDerivedMetrics = {
  market_cap?: number | null;
  pe_ttm?: number | null;
  pb_ratio?: number | null;
  ps_ratio?: number | null;
  dividend_yield?: number | null;
};

export type StockSnapshot = {
  stock: Stock;
  quote: StockQuote;
  metrics: StockDerivedMetrics;
};

export type Report = {
  id: number;
  user_id?: number | null;
  report_type: string;
  title: string;
  summary?: string | null;
  content_markdown: string;
  content_html?: string | null;
  ai_model?: string | null;
  prompt_profile: Record<string, unknown>;
  status: "generating" | "completed" | "failed";
  generated_at: string;
  sent_email: boolean;
  sent_bark: boolean;
};

export type User = {
  id: number;
  username: string;
  display_name?: string | null;
  email?: string | null;
  is_active: boolean;
};

export type Session = {
  token: string;
  token_type: "bearer";
  expires_at: string;
  user: User;
};

export type ConfigStatusItem = {
  key: string;
  label: string;
  configured: boolean;
  detail?: string | null;
};

export type ConfigStatus = {
  items: ConfigStatusItem[];
  provider_sources: string[];
  realtime_quote_cache_enabled: boolean;
  tushare_rt_k_enabled: boolean;
  bark_notification_enabled: boolean;
};

export type ImportAiConfig = {
  base_url?: string | null;
  model?: string | null;
  api_key_configured: boolean;
  api_key_saved: boolean;
  api_key_masked?: string | null;
  source: string;
};

export type StockBasicInfoRefreshResult = {
  source: string;
  total: number;
  updated: number;
  unchanged: number;
  missing: number;
  errors: Array<{ source: string; error: string }>;
};

export type WatchlistProfile = {
  id?: number | null;
  attention_level: "low" | "medium" | "high";
  focus_type?: string | null;
  price_anchor?: number | null;
  reason?: string | null;
  tags: string[];
  note?: string | null;
  analysis_report?: string | null;
};

export type HoldingProfile = {
  id?: number | null;
  quantity: number;
  average_cost: number;
  broker?: string | null;
  trade_strategy?: string | null;
  position_note?: string | null;
  updated_at?: string | null;
};

export type HoldingHistory = {
  id: number;
  quantity: number;
  average_cost: number;
  broker?: string | null;
  trade_strategy?: string | null;
  position_note?: string | null;
  updated_at: string;
  archived_at: string;
};

export type PortfolioStock = Stock & {
  holding_id?: number | null;
  quantity: number;
  average_cost: number;
  current_price?: number | null;
  change_percent?: number | null;
  profit_loss?: number | null;
  profit_loss_pct?: number | null;
  broker?: string | null;
  trade_strategy?: string | null;
  trade_count: number;
  is_past_holding: boolean;
};

export type TradeRecord = {
  id: number;
  trade_type: "buy" | "sell";
  trade_date: string;
  price: number;
  quantity: number;
  amount: number;
  fee: number;
  reason?: string | null;
  note?: string | null;
  created_at: string;
  updated_at: string;
};

export type TradeRecordCreate = {
  trade_type: "buy" | "sell";
  trade_date: string;
  price: number;
  quantity: number;
  fee: number;
  reason?: string | null;
  note?: string | null;
};

export type StockProfile = {
  stock: Stock;
  watchlist: WatchlistProfile;
  holding: HoldingProfile;
  holding_history: HoldingHistory[];
  trades: TradeRecord[];
};

export type StockProfileUpdate = {
  attention_level: "low" | "medium" | "high";
  focus_type?: string | null;
  price_anchor?: number | null;
  reason?: string | null;
  tags: string[];
  note?: string | null;
  analysis_report?: string | null;
  holding: {
    quantity: number;
    average_cost: number;
    broker?: string | null;
    trade_strategy?: string | null;
    position_note?: string | null;
  };
};

export type ImportStockRef = {
  id?: number | null;
  ts_code?: string | null;
  symbol?: string | null;
  name?: string | null;
  matched: boolean;
  created: boolean;
};

export type HoldingImportRow = {
  row_id: string;
  raw_text?: string | null;
  stock_code?: string | null;
  stock_name?: string | null;
  quantity?: number | null;
  average_cost?: number | null;
  broker?: string | null;
  confidence: number;
  stock?: ImportStockRef | null;
  importable: boolean;
  skip_reason?: string | null;
  warnings: string[];
};

export type TradeImportRow = {
  row_id: string;
  raw_text?: string | null;
  stock_code?: string | null;
  stock_name?: string | null;
  trade_type?: "buy" | "sell" | null;
  trade_date?: string | null;
  price?: number | null;
  quantity?: number | null;
  amount?: number | null;
  fee: number;
  reason?: string | null;
  note?: string | null;
  broker?: string | null;
  confidence: number;
  stock?: ImportStockRef | null;
  importable: boolean;
  skip_reason?: string | null;
  warnings: string[];
};

export type BrokerScreenshotRecognizeResponse = {
  import_type: "holding" | "trade";
  broker_hint?: string | null;
  holdings: HoldingImportRow[];
  trades: TradeImportRow[];
  warnings: string[];
};

export type BrokerScreenshotApplyResponse = {
  imported: number;
  skipped: number;
  holdings: HoldingImportRow[];
  trades: TradeImportRow[];
  warnings: string[];
};

export type DataFetchDebugAttempt = {
  attempt: number;
  ok: boolean;
  latency_ms: number;
  source: string;
  from_cache: boolean;
  record_count?: number | null;
  errors: Array<{ source: string; error: string }>;
  error?: string | null;
};

export type DataFetchDebugTest = {
  key: string;
  label: string;
  ok: boolean;
  cache_expected: boolean;
  cache_status: "hit" | "miss" | "failed" | "not_applicable";
  attempts: DataFetchDebugAttempt[];
};

export type DataFetchDebugResult = {
  stock: {
    id: number;
    ts_code: string;
    symbol: string;
    name: string;
  };
  range: {
    start_date: string;
    end_date: string;
    days: number;
  };
  tests: DataFetchDebugTest[];
};

export type BarkDebugResult = {
  ok: boolean;
  sent: boolean;
  title: string;
  message: string;
  error?: string | null;
};

export type AlertSeverity = "info" | "watch" | "warning" | "critical";

export type AlertStockRef = {
  id: number;
  ts_code: string;
  name: string;
};

export type AlertEvent = {
  id: number;
  user_id?: number | null;
  stock_id?: number | null;
  stock?: AlertStockRef | null;
  run_id?: number | null;
  monitor_type?: string | null;
  fingerprint?: string | null;
  severity: AlertSeverity;
  title: string;
  message: string;
  score: number;
  status: string;
  event_time: string;
  raw_context: Record<string, unknown>;
};

export type MonitorRun = {
  id: number;
  user_id?: number | null;
  status: string;
  started_at: string;
  finished_at?: string | null;
  checked_stocks: number;
  checked_holdings: number;
  checked_watchlist: number;
  created_events: number;
  skipped_duplicates: number;
  focus_count: number;
  source: string;
  errors: Array<{ source: string; error: string }>;
};

export type MonitorFocus = {
  id: number;
  user_id?: number | null;
  stock_id: number;
  stock?: AlertStockRef | null;
  run_id?: number | null;
  is_focus: boolean;
  severity: AlertSeverity;
  score: number;
  event_count: number;
  reasons: string[];
  raw_context: Record<string, unknown>;
  updated_at: string;
};

export type MonitorScanSnapshot = {
  id: number;
  user_id?: number | null;
  run_id?: number | null;
  scan_date: string;
  scan_time: string;
  summary_text: string;
  score_index: Record<string, unknown>;
  raw_context: Record<string, unknown>;
};

export type MonitorSetting = {
  id: number;
  user_id?: number | null;
  enabled: boolean;
  settings: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type AlertScanResult = {
  run: MonitorRun;
  created_events: AlertEvent[];
  focus_items: MonitorFocus[];
  skipped_duplicates: number;
  source: string;
  errors: Array<{ source: string; error: string }>;
};

const API_BASE = "/api/v1";
const SESSION_STORAGE_KEY = "stocksentry.session";

let currentToken: string | null = null;

const attentionLevelRank: Record<NonNullable<Stock["attention_level"]>, number> = {
  high: 3,
  medium: 2,
  low: 1
};

export function sortStocksByAttentionLevel<T extends Stock>(stocks: T[]) {
  return [...stocks].sort((left, right) => {
    const leftRank = attentionLevelRank[left.attention_level ?? "medium"];
    const rightRank = attentionLevelRank[right.attention_level ?? "medium"];
    return rightRank - leftRank;
  });
}

export function setAuthToken(token: string | null) {
  currentToken = token;
}

export function saveSession(session: Session) {
  localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
  setAuthToken(session.token);
}

export function loadSession(): Session | null {
  const raw = localStorage.getItem(SESSION_STORAGE_KEY);
  if (!raw) {
    return null;
  }
  try {
    const session = JSON.parse(raw) as Session;
    if (new Date(session.expires_at).getTime() <= Date.now()) {
      clearSession();
      return null;
    }
    setAuthToken(session.token);
    return session;
  } catch {
    clearSession();
    return null;
  }
}

export function clearSession() {
  localStorage.removeItem(SESSION_STORAGE_KEY);
  setAuthToken(null);
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const isFormData = options?.body instanceof FormData;
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(currentToken ? { Authorization: `Bearer ${currentToken}` } : {}),
      ...options?.headers
    },
    ...options
  });

  if (!response.ok) {
    if (response.status === 401 && currentToken) {
      clearSession();
      window.location.reload();
    }
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export function login(username: string, password: string) {
  return request<Session>("/users/login", {
    method: "POST",
    body: JSON.stringify({ username, password })
  });
}

export function getMe() {
  return request<User>("/users/me");
}

export function listStocks() {
  return request<Stock[]>("/stocks").then(sortStocksByAttentionLevel);
}

export function listPortfolioStocks(realtime = false) {
  return request<PortfolioStock[]>(`/stocks/portfolio?realtime=${realtime ? "true" : "false"}`);
}

export function getStock(stockId: number) {
  return request<Stock>(`/stocks/${stockId}`);
}

export function getStockHistory(stockId: number, period: "daily" | "weekly" | "monthly") {
  return request<StockHistory>(`/stocks/${stockId}/history?period=${period}`);
}

export function getIndustryIndexTrend(indexCode: string) {
  return request<IndustryIndexTrend>(`/stocks/industry-index/${encodeURIComponent(indexCode)}/trend`);
}

export function getStockPriceDistribution(stockId: number, days = 183, bins = 100) {
  const params = new URLSearchParams({ days: String(days), bins: String(bins) });
  return request<StockPriceDistribution>(`/stocks/${stockId}/price-distribution?${params.toString()}`);
}

export function getStockFinancialTrend(stockId: number) {
  return request<StockFinancialTrend>(`/stocks/${stockId}/financials`);
}

export function getStockValuation(stockId: number, days = 183) {
  const params = new URLSearchParams({ days: String(days) });
  return request<StockValuation>(`/stocks/${stockId}/valuation?${params.toString()}`);
}

export function getStockSnapshot(stockId: number, realtime = true) {
  return request<StockSnapshot>(`/stocks/${stockId}/snapshot?realtime=${realtime ? "true" : "false"}`);
}

export function listReports() {
  return request<Report[]>("/reports");
}

export function createPreliminaryReport(stockId: number) {
  return request<Report>("/reports/preliminary", {
    method: "POST",
    body: JSON.stringify({ stock_id: stockId })
  });
}

export function deleteReport(reportId: number) {
  return request<{ message: string }>(`/reports/${reportId}`, {
    method: "DELETE"
  });
}

export function getStockProfile(stockId: number) {
  return request<StockProfile>(`/stocks/${stockId}/profile`);
}

export function updateStockProfile(stockId: number, profile: StockProfileUpdate) {
  return request<StockProfile>(`/stocks/${stockId}/profile`, {
    method: "PUT",
    body: JSON.stringify(profile)
  });
}

export function createStockTrade(stockId: number, trade: TradeRecordCreate) {
  return request<TradeRecord>(`/stocks/${stockId}/profile/trades`, {
    method: "POST",
    body: JSON.stringify(trade)
  });
}

export function deleteStockTrade(stockId: number, tradeId: number) {
  return request<{ message: string }>(`/stocks/${stockId}/profile/trades/${tradeId}`, {
    method: "DELETE"
  });
}

export function createStock(stock: Stock) {
  return request<Stock>("/stocks", {
    method: "POST",
    body: JSON.stringify({
      ...stock,
      is_active: stock.is_active ?? true
    })
  });
}

export function deleteStock(stockId: number) {
  return request<{ message: string }>(`/stocks/${stockId}`, {
    method: "DELETE"
  });
}

export function lookupStock(query: string) {
  return request<StockCandidate>("/stocks/lookup", {
    method: "POST",
    body: JSON.stringify({ query })
  });
}

export function getConfigStatus() {
  return request<ConfigStatus>("/config/status");
}

export function getImportAiConfig() {
  return request<ImportAiConfig>("/config/import-ai");
}

export function updateImportAiConfig(payload: {
  base_url?: string | null;
  model?: string | null;
  api_key?: string | null;
  clear_api_key?: boolean;
}) {
  return request<ImportAiConfig>("/config/import-ai", {
    method: "PATCH",
    body: JSON.stringify(payload)
  });
}

export function updateTushareRtKConfig(enabled: boolean) {
  return request<ConfigStatus>("/config/tushare-rt-k", {
    method: "PATCH",
    body: JSON.stringify({ enabled })
  });
}

export function updateRealtimeQuoteCacheConfig(enabled: boolean) {
  return request<ConfigStatus>("/config/realtime-quote-cache", {
    method: "PATCH",
    body: JSON.stringify({ enabled })
  });
}

export function updateBarkNotificationConfig(enabled: boolean) {
  return request<ConfigStatus>("/config/bark-notification", {
    method: "PATCH",
    body: JSON.stringify({ enabled })
  });
}

export function refreshStockBasicInfo(stockId?: number) {
  const path = stockId ? `/stocks/${stockId}/basic-info/refresh` : "/stocks/basic-info/refresh";
  return request<StockBasicInfoRefreshResult>(path, {
    method: "POST"
  });
}

export function runDataFetchDebug(stockId?: number | null, days = 30) {
  const params = new URLSearchParams({ days: String(days) });
  if (stockId) {
    params.set("stock_id", String(stockId));
  }
  return request<DataFetchDebugResult>(`/debug/data-fetch?${params.toString()}`);
}

export function runBarkNotificationDebug() {
  return request<BarkDebugResult>("/debug/bark-notification", {
    method: "POST"
  });
}

export function recognizeBrokerScreenshot(
  importType: "holding" | "trade",
  file: File,
  stockId?: number | null,
  broker?: string | null
) {
  const formData = new FormData();
  formData.set("import_type", importType);
  formData.set("file", file);
  if (stockId) {
    formData.set("stock_id", String(stockId));
  }
  if (broker) {
    formData.set("broker", broker);
  }
  return request<BrokerScreenshotRecognizeResponse>("/imports/broker-screenshot/recognize", {
    method: "POST",
    body: formData
  });
}

export function applyBrokerScreenshotImport(payload: {
  import_type: "holding" | "trade";
  holdings?: HoldingImportRow[];
  trades?: TradeImportRow[];
}) {
  return request<BrokerScreenshotApplyResponse>("/imports/broker-screenshot/apply", {
    method: "POST",
    body: JSON.stringify({
      import_type: payload.import_type,
      holdings: payload.holdings ?? [],
      trades: payload.trades ?? []
    })
  });
}

export function listAlertEvents(limit = 50) {
  return request<AlertEvent[]>(`/alerts/events?limit=${limit}`);
}

export function listMonitorFocus() {
  return request<MonitorFocus[]>("/alerts/monitor/focus");
}

export function listMonitorRuns(limit = 20) {
  return request<MonitorRun[]>(`/alerts/monitor/runs?limit=${limit}`);
}

export function listMonitorSnapshots(limit = 20, dailyLatest = false) {
  return request<MonitorScanSnapshot[]>(
    `/alerts/monitor/snapshots?limit=${limit}&daily_latest=${dailyLatest ? "true" : "false"}`
  );
}

export function getMonitorSetting() {
  return request<MonitorSetting>("/alerts/monitor/settings");
}

export function updateMonitorSetting(payload: Partial<Pick<MonitorSetting, "enabled" | "settings">>) {
  return request<MonitorSetting>("/alerts/monitor/settings", {
    method: "PUT",
    body: JSON.stringify(payload)
  });
}

export function scanAlerts(sendNotifications = true) {
  return request<AlertScanResult>(`/alerts/scan?send_notifications=${sendNotifications ? "true" : "false"}`, {
    method: "POST"
  });
}
