import { useEffect, useMemo, useRef, useState } from "react";
import { FilePenLine } from "lucide-react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { PageHeader } from "../components/PageHeader";
import { StockProfileDialog } from "../components/StockProfileDialog";
import {
  getStockSnapshot,
  getStockHistory,
  listStocks,
  type KlinePoint,
  type Stock,
  type StockHistory,
  type StockSnapshot
} from "../services/api";

type StockDetailPageProps = {
  basicInfoScrollRequest?: number;
  selectedStockId?: number | null;
};

const REALTIME_SNAPSHOT_STORAGE_KEY = "stocksentry.stockDetail.realtime";

function readRealtimePreference() {
  return localStorage.getItem(REALTIME_SNAPSHOT_STORAGE_KEY) === "true";
}

function formatNumber(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
}

function formatCompactNumber(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  if (Math.abs(value) >= 100_000_000) {
    return `${(value / 100_000_000).toLocaleString("zh-CN", { maximumFractionDigits: 2 })} 亿`;
  }
  if (Math.abs(value) >= 10_000) {
    return `${(value / 10_000).toLocaleString("zh-CN", { maximumFractionDigits: 2 })} 万`;
  }
  return formatNumber(value);
}

function formatSignificantNumber(value?: number | null, maximumSignificantDigits = 4) {
  if (value === null || value === undefined) {
    return "-";
  }
  return value.toLocaleString("zh-CN", { maximumSignificantDigits });
}

function formatMarketValue(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  if (Math.abs(value) >= 1_000_000_000_000) {
    return `${formatSignificantNumber(value / 1_000_000_000_000)} 万亿`;
  }
  if (Math.abs(value) >= 100_000_000) {
    return `${formatSignificantNumber(value / 100_000_000)} 亿`;
  }
  if (Math.abs(value) >= 10_000) {
    return `${formatSignificantNumber(value / 10_000)} 万`;
  }
  return formatSignificantNumber(value);
}

function formatShareCount(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  if (Math.abs(value) >= 100_000_000) {
    return `${formatSignificantNumber(value / 100_000_000)} 亿`;
  }
  if (Math.abs(value) >= 10_000) {
    return `${formatSignificantNumber(value / 10_000)} 万`;
  }
  return formatSignificantNumber(value);
}

function formatPercent(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return `${value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })}%`;
}

function formatSignedPercent(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })}%`;
}

function formatDate(value?: string | null) {
  if (!value) {
    return "-";
  }
  return value.slice(0, 10);
}

function joinPair(primary: string, secondary: string) {
  return `${primary} / ${secondary}`;
}

function MetricItem({
  label,
  value,
  tone,
  className
}: {
  label: string;
  value: string;
  tone?: "up" | "down";
  className?: string;
}) {
  return (
    <div className={className}>
      <dt>{label}</dt>
      <dd className={tone}>{value}</dd>
    </div>
  );
}

function ValuationMetric({
  pe,
  pb,
  dividendYield
}: {
  pe?: number | null;
  pb?: number | null;
  dividendYield?: number | null;
}) {
  return (
    <div className="valuation-metric">
      <dt>市盈率 / 市净率 / 股息率</dt>
      <dd>
        {formatNumber(pe)} / {formatNumber(pb)} / {formatPercent(dividendYield)}
      </dd>
    </div>
  );
}

function KlineTooltip({ active, payload }: { active?: boolean; payload?: Array<{ payload: KlinePoint }> }) {
  if (!active || !payload?.length) {
    return null;
  }
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <strong>{point.trade_date}</strong>
      <span>开盘 {formatNumber(point.open)}</span>
      <span>最高 {formatNumber(point.high)}</span>
      <span>最低 {formatNumber(point.low)}</span>
      <span>收盘 {formatNumber(point.close)}</span>
      <span>成交量 {formatNumber(point.volume)}</span>
    </div>
  );
}

function KlineChart({
  title,
  history,
  isLoading,
  error
}: {
  title: string;
  history: StockHistory | null;
  isLoading: boolean;
  error: string | null;
}) {
  const data = history?.points ?? [];
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>{title}</h2>
        <span>{isLoading ? "加载中" : history ? `${history.source} · ${data.length} 条` : error ? "加载失败" : "等待选择股票"}</span>
      </div>
      <div className="kline-chart">
        {isLoading ? (
          <div className="empty-state">加载中</div>
        ) : data.length > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data}>
              <CartesianGrid stroke="#edf0ea" vertical={false} />
              <XAxis dataKey="trade_date" minTickGap={28} tick={{ fontSize: 12 }} />
              <YAxis yAxisId="price" domain={["dataMin", "dataMax"]} tick={{ fontSize: 12 }} />
              <YAxis yAxisId="volume" orientation="right" hide />
              <Tooltip content={<KlineTooltip />} />
              <Bar yAxisId="volume" dataKey="volume" fill="#d7decd" barSize={8} />
              <Line
                yAxisId="price"
                type="monotone"
                dataKey="close"
                dot={false}
                stroke="#245c45"
                strokeWidth={2}
              />
              <Line
                yAxisId="price"
                type="monotone"
                dataKey="high"
                dot={false}
                stroke="#b85b38"
                strokeDasharray="3 4"
                strokeWidth={1}
              />
              <Line
                yAxisId="price"
                type="monotone"
                dataKey="low"
                dot={false}
                stroke="#4b7c9e"
                strokeDasharray="3 4"
                strokeWidth={1}
              />
            </ComposedChart>
          </ResponsiveContainer>
        ) : (
          <div className="empty-state">{error || "暂无历史行情数据"}</div>
        )}
      </div>
    </section>
  );
}

export function StockDetailPage({ basicInfoScrollRequest = 0, selectedStockId }: StockDetailPageProps) {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [activeStockId, setActiveStockId] = useState<number | null>(selectedStockId ?? null);
  const [isPickerExpanded, setIsPickerExpanded] = useState(false);
  const [daily, setDaily] = useState<StockHistory | null>(null);
  const [weekly, setWeekly] = useState<StockHistory | null>(null);
  const [monthly, setMonthly] = useState<StockHistory | null>(null);
  const [snapshot, setSnapshot] = useState<StockSnapshot | null>(null);
  const [isRealtimeEnabled, setIsRealtimeEnabled] = useState(readRealtimePreference);
  const [stockListError, setStockListError] = useState<string | null>(null);
  const [snapshotError, setSnapshotError] = useState<string | null>(null);
  const [dailyError, setDailyError] = useState<string | null>(null);
  const [weeklyError, setWeeklyError] = useState<string | null>(null);
  const [monthlyError, setMonthlyError] = useState<string | null>(null);
  const [isSnapshotLoading, setIsSnapshotLoading] = useState(false);
  const [isDailyLoading, setIsDailyLoading] = useState(false);
  const [isWeeklyLoading, setIsWeeklyLoading] = useState(false);
  const [isMonthlyLoading, setIsMonthlyLoading] = useState(false);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const basicInfoRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    void listStocks()
      .then((items) => {
        setStocks(items);
        if (!activeStockId && items[0]?.id) {
          setActiveStockId(items[0].id);
        }
      })
      .catch((err) => setStockListError(err instanceof Error ? err.message : "无法加载股票列表"));
  }, []);

  useEffect(() => {
    if (selectedStockId) {
      setActiveStockId(selectedStockId);
    }
  }, [selectedStockId]);

  useEffect(() => {
    if (!activeStockId) {
      return;
    }
    let isCancelled = false;

    setSnapshot(null);
    setDaily(null);
    setWeekly(null);
    setMonthly(null);
    setSnapshotError(null);
    setDailyError(null);
    setWeeklyError(null);
    setMonthlyError(null);
    setIsSnapshotLoading(true);
    setIsDailyLoading(true);
    setIsWeeklyLoading(true);
    setIsMonthlyLoading(true);

    void getStockSnapshot(activeStockId, isRealtimeEnabled)
      .then((stockSnapshot) => {
        if (!isCancelled) {
          setSnapshot(stockSnapshot);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setSnapshotError(err instanceof Error ? err.message : "无法加载股票基本信息");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsSnapshotLoading(false);
        }
      });

    void getStockHistory(activeStockId, "daily")
      .then((dailyHistory) => {
        if (!isCancelled) {
          setDaily(dailyHistory);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setDailyError(err instanceof Error ? err.message : "无法加载日 K 线");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsDailyLoading(false);
        }
      });

    void getStockHistory(activeStockId, "weekly")
      .then((weeklyHistory) => {
        if (!isCancelled) {
          setWeekly(weeklyHistory);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setWeeklyError(err instanceof Error ? err.message : "无法加载周 K 线");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsWeeklyLoading(false);
        }
      });

    void getStockHistory(activeStockId, "monthly")
      .then((monthlyHistory) => {
        if (!isCancelled) {
          setMonthly(monthlyHistory);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setMonthlyError(err instanceof Error ? err.message : "无法加载月 K 线");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsMonthlyLoading(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [activeStockId, isRealtimeEnabled]);

  useEffect(() => {
    localStorage.setItem(REALTIME_SNAPSHOT_STORAGE_KEY, String(isRealtimeEnabled));
  }, [isRealtimeEnabled]);

  useEffect(() => {
    if (!basicInfoScrollRequest) {
      return;
    }
    const frame = window.requestAnimationFrame(() => {
      basicInfoRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [basicInfoScrollRequest]);

  const activeListStock = useMemo(
    () => stocks.find((item) => item.id === activeStockId),
    [stocks, activeStockId]
  );
  const activeSnapshot = snapshot?.stock.id === activeStockId ? snapshot : null;
  const stock = useMemo(
    () =>
      activeListStock ??
      activeSnapshot?.stock ??
      daily?.stock ??
      weekly?.stock ??
      monthly?.stock,
    [activeListStock, activeSnapshot, daily, weekly, monthly]
  );
  const visibleStocks = isPickerExpanded ? stocks : stocks.slice(0, 8);
  const priceTone =
    activeSnapshot?.quote.change_percent === undefined || activeSnapshot.quote.change_percent === null
      ? undefined
      : activeSnapshot.quote.change_percent >= 0
        ? "up"
        : "down";

  return (
    <>
      <PageHeader title="股票详情" eyebrow="基础信息、日 K、周 K 与月 K" />
      <section className="stock-detail-layout">
        <section className="panel stock-picker">
          <div className="panel-title">
            <h2>关注池</h2>
            <span>{stocks.length} 只股票</span>
          </div>
          <div className="stock-picker-list">
            {visibleStocks.map((item) => (
              <button
                className={item.id === activeStockId ? "stock-picker-item active" : "stock-picker-item"}
                key={item.id ?? item.ts_code}
                onClick={() => item.id && setActiveStockId(item.id)}
                type="button"
              >
                <strong>{item.name}</strong>
                <span>{item.ts_code}</span>
              </button>
            ))}
            {stocks.length === 0 ? <div className="empty-state">关注池暂无股票</div> : null}
          </div>
          {stocks.length > 8 ? (
            <button
              className="secondary-button stock-picker-toggle"
              onClick={() => setIsPickerExpanded((value) => !value)}
              type="button"
            >
              {isPickerExpanded ? "收起股票" : "展开全部"}
            </button>
          ) : null}
        </section>

        <div className="stock-detail-main">
          <section className="panel" ref={basicInfoRef}>
            <div className="panel-title">
              <div className="stock-info-title">
                <h2>基本信息</h2>
                {stock ? (
                  <span>
                    <strong>{stock.name}</strong>
                    <span>{stock.ts_code} · {stock.industry || "-"} · {stock.area || "-"}</span>
                  </span>
                ) : null}
              </div>
              <div className="stock-info-actions">
                <button
                  className="secondary-button stock-profile-entry"
                  disabled={!stock}
                  onClick={() => setIsProfileOpen(true)}
                  title="查看和编辑股票信息"
                  type="button"
                >
                  <FilePenLine size={15} />
                  信息
                </button>
                <label className="realtime-switch">
                  <span>实时</span>
                  <input
                    checked={isRealtimeEnabled}
                    onChange={(event) => setIsRealtimeEnabled(event.target.checked)}
                    type="checkbox"
                  />
                  <span className="realtime-switch-track" aria-hidden="true" />
                </label>
                <span>{isSnapshotLoading ? "加载中" : activeSnapshot ? `${activeSnapshot.quote.source} · ${formatDate(activeSnapshot.quote.trade_date)}` : snapshotError ? "加载失败" : "等待数据"}</span>
              </div>
            </div>
            {stock ? (
              <div className="stock-info-sections">
                <dl className="stock-meta-grid">
                  <MetricItem
                    label="最新价（涨跌幅）"
                    value={`${formatNumber(activeSnapshot?.quote.price)}（${formatSignedPercent(activeSnapshot?.quote.change_percent)}）`}
                    tone={priceTone}
                  />
                  <MetricItem
                    label="成交量/总股本"
                    value={joinPair(
                      formatCompactNumber(activeSnapshot?.quote.volume),
                      formatShareCount(stock.shares_outstanding)
                    )}
                  />
                  <MetricItem
                    label="成交额/总市值"
                    value={joinPair(
                      formatCompactNumber(activeSnapshot?.quote.amount),
                      formatMarketValue(activeSnapshot?.metrics.market_cap)
                    )}
                  />
                  <MetricItem
                    label="52 周最高/最低点"
                    value={joinPair(
                      formatNumber(activeSnapshot?.quote.fifty_two_week_high),
                      formatNumber(activeSnapshot?.quote.fifty_two_week_low)
                    )}
                  />
                  <ValuationMetric
                    pe={activeSnapshot?.metrics.pe_ttm}
                    pb={activeSnapshot?.metrics.pb_ratio}
                    dividendYield={activeSnapshot?.metrics.dividend_yield}
                  />
                  <MetricItem
                    label="营收 TTM（净利润 TTM）"
                    value={`${formatMarketValue(stock.revenue_ttm)}（${formatMarketValue(stock.net_income_ttm)}）`}
                  />
                  <MetricItem label="每股收益 TTM" value={formatNumber(stock.eps_ttm)} />
                  <MetricItem label="每股净资产" value={formatNumber(stock.book_value_per_share)} />
                  <MetricItem label="基本面更新" value={formatDate(stock.fundamentals_updated_at)} />
                </dl>
              </div>
            ) : (
              <div className="empty-state">请选择一只股票</div>
            )}
            {snapshotError ? <p className="error-text">{snapshotError}</p> : null}
            {stockListError ? <p className="error-text">{stockListError}</p> : null}
          </section>

          <div className="kline-grid">
            <KlineChart
              title="过去六个月日 K 线"
              history={daily}
              isLoading={isDailyLoading}
              error={dailyError}
            />
            <KlineChart
              title="过去两年周 K 线"
              history={weekly}
              isLoading={isWeeklyLoading}
              error={weeklyError}
            />
            <KlineChart
              title="过去十年月 K 线"
              history={monthly}
              isLoading={isMonthlyLoading}
              error={monthlyError}
            />
          </div>
        </div>
      </section>
      <StockProfileDialog stock={isProfileOpen ? stock ?? null : null} onClose={() => setIsProfileOpen(false)} />
    </>
  );
}
