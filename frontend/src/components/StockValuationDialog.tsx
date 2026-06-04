import { useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import {
  getStockValuation,
  type Stock,
  type StockValuation,
  type StockValuationPoint
} from "../services/api";

type StockValuationDialogProps = {
  stock: Stock | null;
  onClose: () => void;
};

type ValuationMode = "ttm" | "static";

const TTM_KEYS = ["pe_ttm", "pb", "dv_ttm"] as const;
const STATIC_KEYS = ["pe", "ps", "dv_ratio"] as const;

const valuationLabels: Record<string, string> = {
  pe_ttm: "市盈率TTM",
  pb: "市净率",
  dv_ttm: "股息率TTM",
  pe: "市盈率",
  ps: "市销率",
  dv_ratio: "股息率"
};

function formatNumber(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
}

function formatDate(value?: string | null) {
  if (!value) {
    return "-";
  }
  return value.slice(0, 10);
}

function hasMetricValue(point: StockValuationPoint, keys: readonly string[]) {
  return keys.some((key) => {
    const value = point[key as keyof StockValuationPoint];
    return typeof value === "number" && Number.isFinite(value);
  });
}

function ValuationTooltip({
  active,
  payload
}: {
  active?: boolean;
  payload?: Array<{ dataKey?: string; payload: StockValuationPoint; value?: number | null }>;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <strong>{formatDate(point.trade_date)}</strong>
      {payload.map((item) => {
        const key = String(item.dataKey ?? "");
        if (!valuationLabels[key]) {
          return null;
        }
        return (
          <span key={key}>
            {valuationLabels[key]} {formatNumber(item.value)}
          </span>
        );
      })}
    </div>
  );
}

export function StockValuationDialog({ stock, onClose }: StockValuationDialogProps) {
  const [valuation, setValuation] = useState<StockValuation | null>(null);
  const [mode, setMode] = useState<ValuationMode>("ttm");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!stock?.id) {
      return;
    }
    let isCancelled = false;
    setValuation(null);
    setError(null);
    setIsLoading(true);
    void getStockValuation(stock.id)
      .then((nextValuation) => {
        if (!isCancelled) {
          setValuation(nextValuation);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setError(err instanceof Error ? err.message : "无法加载股票估值信息");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsLoading(false);
        }
      });
    return () => {
      isCancelled = true;
    };
  }, [stock?.id]);

  const points = valuation?.points ?? [];
  const visibleKeys = mode === "ttm" ? TTM_KEYS : STATIC_KEYS;
  const visiblePoints = useMemo(
    () => points.filter((point) => hasMetricValue(point, visibleKeys)),
    [points, visibleKeys]
  );

  if (!stock) {
    return null;
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog valuation-dialog" role="dialog" aria-modal="true" aria-label="股票估值信息窗口">
        <header className="dialog-header">
          <div>
            <h2>股票估值信息窗口</h2>
            <span>
              {stock.name} · {stock.ts_code} ·{" "}
              {isLoading
                ? "加载中"
                : valuation
                  ? `${valuation.source} · ${formatDate(valuation.start_date)} 至 ${formatDate(valuation.end_date)} · ${points.length} 条`
                  : error
                    ? "加载失败"
                    : "等待数据"}
            </span>
          </div>
          <button className="icon-button" onClick={onClose} title="关闭" type="button">
            <X size={18} />
          </button>
        </header>

        <div className="stock-profile-content valuation-content">
          {error ? <p className="error-text dialog-error">{error}</p> : null}
          <section className="panel valuation-chart-panel">
            <div className="panel-title">
              <h2>过去六个月每日估值</h2>
              <div className="valuation-tools">
                <div className="segmented-control" aria-label="估值指标组">
                  <button
                    className={mode === "ttm" ? "active" : ""}
                    onClick={() => setMode("ttm")}
                    type="button"
                  >
                    TTM估值
                  </button>
                  <button
                    className={mode === "static" ? "active" : ""}
                    onClick={() => setMode("static")}
                    type="button"
                  >
                    静态估值
                  </button>
                </div>
                <span>{isLoading ? "加载中" : `${visiblePoints.length} 个交易日`}</span>
              </div>
            </div>
            <div className="valuation-chart">
              {isLoading ? (
                <div className="empty-state">加载中</div>
              ) : visiblePoints.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={visiblePoints} margin={{ top: 8, right: 18, bottom: 4, left: 8 }}>
                    <CartesianGrid stroke="#edf0ea" vertical={false} />
                    <XAxis dataKey="trade_date" minTickGap={30} tick={{ fontSize: 12 }} tickFormatter={formatDate} />
                    <YAxis
                      yAxisId="ratio"
                      tick={{ fontSize: 12 }}
                      tickFormatter={(value) => formatNumber(Number(value))}
                      width={48}
                    />
                    <YAxis
                      yAxisId="percent"
                      orientation="right"
                      tick={{ fontSize: 12 }}
                      tickFormatter={(value) => `${formatNumber(Number(value))}%`}
                      width={54}
                    />
                    <Tooltip content={<ValuationTooltip />} />
                    <Line
                      yAxisId="ratio"
                      type="monotone"
                      dataKey={visibleKeys[0]}
                      dot={false}
                      name={valuationLabels[visibleKeys[0]]}
                      stroke="#245c45"
                      strokeWidth={2}
                    />
                    <Line
                      yAxisId="ratio"
                      type="monotone"
                      dataKey={visibleKeys[1]}
                      dot={false}
                      name={valuationLabels[visibleKeys[1]]}
                      stroke="#4b7c9e"
                      strokeWidth={2}
                    />
                    <Line
                      yAxisId="percent"
                      type="monotone"
                      dataKey={visibleKeys[2]}
                      dot={false}
                      name={valuationLabels[visibleKeys[2]]}
                      stroke="#b85b38"
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="empty-state">{error || "暂无估值数据"}</div>
              )}
            </div>
            <div className="valuation-legend">
              <span><i className="swatch valuation-primary" />{valuationLabels[visibleKeys[0]]}</span>
              <span><i className="swatch valuation-secondary" />{valuationLabels[visibleKeys[1]]}</span>
              <span><i className="swatch valuation-percent" />{valuationLabels[visibleKeys[2]]}</span>
            </div>
          </section>
        </div>
      </section>
    </div>
  );
}
