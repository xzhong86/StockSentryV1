export type Stock = {
  id?: number;
  ts_code: string;
  symbol: string;
  name: string;
  market: "SSE" | "SZSE" | "BSE";
  industry?: string | null;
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
};

export type StockBasicInfoRefreshResult = {
  source: string;
  total: number;
  updated: number;
  unchanged: number;
  missing: number;
  errors: Array<{ source: string; error: string }>;
};

const API_BASE = "/api/v1";
const SESSION_STORAGE_KEY = "stocksentry.session";

let currentToken: string | null = null;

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
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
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
  return request<Stock[]>("/stocks");
}

export function getStock(stockId: number) {
  return request<Stock>(`/stocks/${stockId}`);
}

export function getStockHistory(stockId: number, period: "daily" | "weekly" | "monthly") {
  return request<StockHistory>(`/stocks/${stockId}/history?period=${period}`);
}

export function getStockSnapshot(stockId: number, realtime = true) {
  return request<StockSnapshot>(`/stocks/${stockId}/snapshot?realtime=${realtime ? "true" : "false"}`);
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

export function refreshStockBasicInfo() {
  return request<StockBasicInfoRefreshResult>("/stocks/basic-info/refresh", {
    method: "POST"
  });
}
