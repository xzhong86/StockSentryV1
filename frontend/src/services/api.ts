export type Stock = {
  id?: number;
  ts_code: string;
  symbol: string;
  name: string;
  market: "SSE" | "SZSE" | "BSE";
  industry?: string | null;
  area?: string | null;
  is_active?: boolean;
};

export type StockCandidate = Stock & {
  exists: boolean;
};

const API_BASE = "/api/v1";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...options?.headers
    },
    ...options
  });

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed with status ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export function listStocks() {
  return request<Stock[]>("/stocks");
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
