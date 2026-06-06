import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { ChevronDown, FilePenLine } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { PageHeader } from "../components/PageHeader";
import { IndustryTrendDialog } from "../components/IndustryTrendDialog";
import { StockProfileDialog } from "../components/StockProfileDialog";
import { StockValuationDialog } from "../components/StockValuationDialog";
import {
  refreshStockBasicInfo,
  getStockSnapshot,
  getStockHistory,
  getStockFinancialTrend,
  getStockPriceDistribution,
  listStocks,
  type FinancialTrendPoint,
  type KlinePoint,
  type PriceDistributionBin,
  type Stock,
  type StockBasicInfoRefreshResult,
  type StockFinancialTrend,
  type StockHistory,
  type StockPriceDistribution,
  type StockSnapshot
} from "../services/api";

type StockDetailPageProps = {
  basicInfoScrollRequest?: number;
  selectedStockId?: number | null;
};

const PRICE_DISTRIBUTION_RANGES = [
  { label: "六个月", days: 183 },
  { label: "一年", days: 370 },
  { label: "两年", days: 730 }
] as const;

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

function formatChartMarketValue(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return `${formatSignificantNumber(value / 100_000_000)} 亿`;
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

function formatSwIndustry(stock?: Stock | null) {
  const parts = [stock?.sw_l1_name, stock?.sw_l2_name, stock?.sw_l3_name].filter(Boolean);
  return parts.length > 0 ? parts.join(" / ") : "-";
}

function MetricItem({
  label,
  value,
  tone,
  className,
  onClick,
  title
}: {
  label: string;
  value: string;
  tone?: "up" | "down";
  className?: string;
  onClick?: () => void;
  title?: string;
}) {
  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (!onClick) {
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onClick();
    }
  }

  return (
    <div
      className={[className, onClick ? "metric-action-card" : ""].filter(Boolean).join(" ")}
      onClick={onClick}
      onKeyDown={handleKeyDown}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      title={title}
    >
      <dt>{label}</dt>
      <dd className={tone}>{value}</dd>
    </div>
  );
}

function ValuationMetric({
  pe,
  pb,
  dividendYield,
  onClick
}: {
  pe?: number | null;
  pb?: number | null;
  dividendYield?: number | null;
  onClick?: () => void;
}) {
  return (
    <MetricItem
      className="valuation-metric"
      label="市盈率 / 市净率 / 股息率"
      onClick={onClick}
      title={onClick ? "查看股票估值信息" : undefined}
      value={`${formatNumber(pe)} / ${formatNumber(pb)} / ${formatPercent(dividendYield)}`}
    />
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

function PriceDistributionTooltip({
  active,
  payload
}: {
  active?: boolean;
  payload?: Array<{ payload: PriceDistributionBin }>;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const bin = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <strong>{formatNumber(bin.price_start)} - {formatNumber(bin.price_end)}</strong>
      <span>分布权重 {formatNumber(bin.value)}</span>
      <span>占比 {formatPercent(bin.percent)}</span>
    </div>
  );
}

function PriceDistributionChart({
  distribution,
  currentPrice,
  selectedDays,
  onSelectedDaysChange,
  isLoading,
  error
}: {
  distribution: StockPriceDistribution | null;
  currentPrice?: number | null;
  selectedDays: number;
  onSelectedDaysChange: (days: number) => void;
  isLoading: boolean;
  error: string | null;
}) {
  const data = distribution?.bins_data ?? [];
  const averageCost = distribution?.holding_average_cost;
  const hasAverageCost = averageCost !== null && averageCost !== undefined && averageCost > 0;
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>价格分布</h2>
        <div className="price-distribution-header-tools">
          <select
            aria-label="价格分布时间范围"
            onChange={(event) => onSelectedDaysChange(Number(event.target.value))}
            value={selectedDays}
          >
            {PRICE_DISTRIBUTION_RANGES.map((range) => (
              <option key={range.days} value={range.days}>
                {range.label}
              </option>
            ))}
          </select>
          <span>
            {isLoading
              ? "加载中"
              : distribution
                ? `${distribution.source} · ${distribution.trade_days} 个交易日 · ${distribution.bins} 桶`
                : error
                  ? "加载失败"
                  : "等待选择股票"}
          </span>
        </div>
      </div>
      <div className="price-distribution-chart">
        {isLoading ? (
          <div className="empty-state">加载中</div>
        ) : data.length > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 18, bottom: 4, left: 8 }}>
              <CartesianGrid stroke="#edf0ea" vertical={false} />
              <XAxis
                dataKey="price_mid"
                domain={["dataMin", "dataMax"]}
                tick={{ fontSize: 12 }}
                tickFormatter={(value) => formatNumber(Number(value))}
                type="number"
              />
              <YAxis tick={{ fontSize: 12 }} width={42} />
              <Tooltip content={<PriceDistributionTooltip />} />
              <Bar dataKey="value" fill="#7a9a82" maxBarSize={10} />
              {currentPrice !== null && currentPrice !== undefined ? (
                <ReferenceLine
                  x={currentPrice}
                  stroke="#b3312b"
                  strokeDasharray="4 4"
                  label={{ value: "现价", position: "insideTopRight", fill: "#b3312b", fontSize: 12 }}
                />
              ) : null}
              {hasAverageCost ? (
                <ReferenceLine
                  x={averageCost}
                  stroke="#4b7c9e"
                  strokeDasharray="4 4"
                  label={{ value: "成本", position: "insideTopLeft", fill: "#4b7c9e", fontSize: 12 }}
                />
              ) : null}
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="empty-state">{error || "暂无价格分布数据"}</div>
        )}
      </div>
    </section>
  );
}

function FinancialTrendTooltip({
  active,
  payload
}: {
  active?: boolean;
  payload?: Array<{ dataKey?: string; payload: FinancialTrendPoint; value?: number | null }>;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const point = payload[0].payload;
  const labels: Record<string, string> = {
    revenue: "营业收入",
    net_profit: "归母净利润",
    gross_margin: "毛利率",
    net_margin: "净利率",
    roe: "ROE",
    operating_cashflow: "经营现金流",
    free_cashflow: "自由现金流",
    debt_to_assets: "资产负债率"
  };
  return (
    <div className="chart-tooltip">
      <strong>{point.quarter}</strong>
      {payload.map((item) => {
        const key = String(item.dataKey ?? "");
        const value = item.value ?? null;
        if (value === null || value === undefined || !labels[key]) {
          return null;
        }
        const formatted = ["gross_margin", "net_margin", "roe", "debt_to_assets"].includes(key)
          ? formatPercent(value)
          : formatChartMarketValue(value);
        return (
          <span key={key}>
            {labels[key]} {formatted}
          </span>
        );
      })}
      {point.revenue_yoy !== null && point.revenue_yoy !== undefined ? (
        <span>收入同比 {formatSignedPercent(point.revenue_yoy)}</span>
      ) : null}
      {point.net_profit_yoy !== null && point.net_profit_yoy !== undefined ? (
        <span>净利同比 {formatSignedPercent(point.net_profit_yoy)}</span>
      ) : null}
    </div>
  );
}

function FinancialTrendChart({
  financials,
  isLoading,
  error
}: {
  financials: StockFinancialTrend | null;
  isLoading: boolean;
  error: string | null;
}) {
  const [viewMode, setViewMode] = useState<"revenue" | "cashflow">("revenue");
  const [isExpanded, setIsExpanded] = useState(false);
  const data = financials?.points ?? [];
  const visibleKeys =
    viewMode === "revenue"
      ? ["revenue", "net_profit", "gross_margin", "net_margin", "roe"]
      : ["operating_cashflow", "free_cashflow", "debt_to_assets"];
  const hasVisibleData = data.some((point) =>
    visibleKeys.some((key) => {
      const value = point[key as keyof FinancialTrendPoint];
      return typeof value === "number" && Number.isFinite(value);
    })
  );
  return (
    <section className={isExpanded ? "panel financial-trend-panel" : "panel financial-trend-panel collapsed"}>
      <div className="panel-title">
        <h2>财务趋势</h2>
        <div className="financial-trend-tools">
          <button
            className={isExpanded ? "icon-button collapse-toggle expanded" : "icon-button collapse-toggle"}
            onClick={() => setIsExpanded((value) => !value)}
            title={isExpanded ? "收起财务趋势" : "展开财务趋势"}
            type="button"
          >
            <ChevronDown size={16} />
          </button>
          <div className="segmented-control" aria-label="财务趋势视图">
            <button
              className={viewMode === "revenue" ? "active" : ""}
              disabled={!isExpanded}
              onClick={() => setViewMode("revenue")}
              type="button"
            >
              营收
            </button>
            <button
              className={viewMode === "cashflow" ? "active" : ""}
              disabled={!isExpanded}
              onClick={() => setViewMode("cashflow")}
              type="button"
            >
              现金流
            </button>
          </div>
          <span>{isLoading ? "加载中" : financials ? `${financials.source} · ${data.length} 季` : error ? "加载失败" : "等待选择股票"}</span>
        </div>
      </div>
      {isExpanded ? (
        <>
          <div className="financial-trend-chart">
            {isLoading ? (
              <div className="empty-state">加载中</div>
            ) : data.length > 0 && hasVisibleData ? (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data} margin={{ top: 8, right: 18, bottom: 4, left: 8 }}>
                  <CartesianGrid stroke="#edf0ea" vertical={false} />
                  <XAxis dataKey="quarter" minTickGap={18} tick={{ fontSize: 12 }} />
                  <YAxis
                    yAxisId="amount"
                    tick={{ fontSize: 12 }}
                    tickFormatter={(value) => `${formatSignificantNumber(Number(value) / 100_000_000)}亿`}
                    width={56}
                  />
                  <YAxis
                    yAxisId="percent"
                    orientation="right"
                    tick={{ fontSize: 12 }}
                    tickFormatter={(value) => `${formatSignificantNumber(Number(value))}%`}
                    width={48}
                  />
                  <Tooltip content={<FinancialTrendTooltip />} />
                  <Bar
                    hide={viewMode !== "revenue"}
                    yAxisId="amount"
                    dataKey="revenue"
                    fill="#7a9a82"
                    maxBarSize={18}
                    name="营业收入"
                  />
                  <Bar
                    hide={viewMode !== "revenue"}
                    yAxisId="amount"
                    dataKey="net_profit"
                    fill="#b85b38"
                    maxBarSize={18}
                    name="归母净利润"
                  />
                  <Line
                    hide={viewMode !== "revenue"}
                    yAxisId="percent"
                    type="monotone"
                    dataKey="gross_margin"
                    dot={false}
                    stroke="#245c45"
                    strokeWidth={2}
                  />
                  <Line
                    hide={viewMode !== "revenue"}
                    yAxisId="percent"
                    type="monotone"
                    dataKey="net_margin"
                    dot={false}
                    stroke="#a24b2a"
                    strokeWidth={2}
                  />
                  <Line
                    hide={viewMode !== "revenue"}
                    yAxisId="percent"
                    type="monotone"
                    dataKey="roe"
                    dot={false}
                    stroke="#5d7b50"
                    strokeWidth={2}
                  />
                  <Bar
                    hide={viewMode !== "cashflow"}
                    yAxisId="amount"
                    dataKey="operating_cashflow"
                    fill="#4b7c9e"
                    maxBarSize={18}
                    name="经营现金流"
                  />
                  <Bar
                    hide={viewMode !== "cashflow"}
                    yAxisId="amount"
                    dataKey="free_cashflow"
                    fill="#6c5d8f"
                    maxBarSize={18}
                    name="自由现金流"
                  />
                  <Line
                    hide={viewMode !== "cashflow"}
                    yAxisId="percent"
                    type="monotone"
                    dataKey="debt_to_assets"
                    dot={false}
                    stroke="#8f5a3c"
                    strokeDasharray="4 4"
                    strokeWidth={2}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            ) : (
              <div className="empty-state">{error || "暂无该组财务指标"}</div>
            )}
          </div>
          <div className="financial-trend-legend">
            {viewMode === "revenue" ? (
              <>
                <span><i className="swatch revenue" />营业收入</span>
                <span><i className="swatch profit" />归母净利润</span>
                <span><i className="swatch margin" />毛利率/净利率/ROE</span>
              </>
            ) : (
              <>
                <span><i className="swatch cashflow" />经营现金流</span>
                <span><i className="swatch free-cashflow" />自由现金流</span>
                <span><i className="swatch debt" />资产负债率</span>
              </>
            )}
          </div>
          {viewMode === "revenue" ? (
            <p className="financial-trend-note">
              营业收入与归母净利润按单季度口径展示：Q1 使用一季报数值，Q2/Q3/Q4 由本年累计值扣减上一报告期累计值计算。
            </p>
          ) : null}
        </>
      ) : null}
    </section>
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
  const [financials, setFinancials] = useState<StockFinancialTrend | null>(null);
  const [priceDistribution, setPriceDistribution] = useState<StockPriceDistribution | null>(null);
  const [priceDistributionDays, setPriceDistributionDays] = useState<number>(PRICE_DISTRIBUTION_RANGES[0].days);
  const [snapshot, setSnapshot] = useState<StockSnapshot | null>(null);
  const [isRealtimeEnabled, setIsRealtimeEnabled] = useState(readRealtimePreference);
  const [stockListError, setStockListError] = useState<string | null>(null);
  const [snapshotError, setSnapshotError] = useState<string | null>(null);
  const [dailyError, setDailyError] = useState<string | null>(null);
  const [weeklyError, setWeeklyError] = useState<string | null>(null);
  const [monthlyError, setMonthlyError] = useState<string | null>(null);
  const [financialsError, setFinancialsError] = useState<string | null>(null);
  const [priceDistributionError, setPriceDistributionError] = useState<string | null>(null);
  const [isSnapshotLoading, setIsSnapshotLoading] = useState(false);
  const [isDailyLoading, setIsDailyLoading] = useState(false);
  const [isWeeklyLoading, setIsWeeklyLoading] = useState(false);
  const [isMonthlyLoading, setIsMonthlyLoading] = useState(false);
  const [isFinancialsLoading, setIsFinancialsLoading] = useState(false);
  const [isPriceDistributionLoading, setIsPriceDistributionLoading] = useState(false);
  const [isRefreshingBasicInfo, setIsRefreshingBasicInfo] = useState(false);
  const [basicInfoRefreshResult, setBasicInfoRefreshResult] = useState<StockBasicInfoRefreshResult | null>(null);
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [isValuationOpen, setIsValuationOpen] = useState(false);
  const [industryTrendIndexCode, setIndustryTrendIndexCode] = useState<string | null>(null);
  const basicInfoRef = useRef<HTMLElement | null>(null);

  async function loadStockList() {
    const items = await listStocks();
    setStocks(items);
    if (!activeStockId && items[0]?.id) {
      setActiveStockId(items[0].id);
    }
    return items;
  }

  useEffect(() => {
    void loadStockList().catch((err) => setStockListError(err instanceof Error ? err.message : "无法加载股票列表"));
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
    setFinancials(null);
    setSnapshotError(null);
    setDailyError(null);
    setWeeklyError(null);
    setMonthlyError(null);
    setFinancialsError(null);
    setIsSnapshotLoading(true);
    setIsDailyLoading(true);
    setIsWeeklyLoading(true);
    setIsMonthlyLoading(true);
    setIsFinancialsLoading(true);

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

    void getStockFinancialTrend(activeStockId)
      .then((financialTrend) => {
        if (!isCancelled) {
          setFinancials(financialTrend);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setFinancialsError(err instanceof Error ? err.message : "无法加载财务趋势");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsFinancialsLoading(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [activeStockId, isRealtimeEnabled]);

  useEffect(() => {
    if (!activeStockId) {
      return;
    }
    let isCancelled = false;

    setPriceDistribution(null);
    setPriceDistributionError(null);
    setIsPriceDistributionLoading(true);

    void getStockPriceDistribution(activeStockId, priceDistributionDays)
      .then((distribution) => {
        if (!isCancelled) {
          setPriceDistribution(distribution);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setPriceDistributionError(err instanceof Error ? err.message : "无法加载价格分布");
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsPriceDistributionLoading(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [activeStockId, priceDistributionDays]);

  useEffect(() => {
    localStorage.setItem(REALTIME_SNAPSHOT_STORAGE_KEY, String(isRealtimeEnabled));
  }, [isRealtimeEnabled]);

  async function handleRefreshBasicInfo() {
    if (!stock?.id) {
      return;
    }
    setIsRefreshingBasicInfo(true);
    setBasicInfoRefreshResult(null);
    setStockListError(null);
    try {
      const result = await refreshStockBasicInfo(stock.id);
      setBasicInfoRefreshResult(result);
      await loadStockList();
      setIsSnapshotLoading(true);
      try {
        setSnapshot(await getStockSnapshot(stock.id, isRealtimeEnabled));
        setSnapshotError(null);
      } catch (err) {
        setSnapshotError(err instanceof Error ? err.message : "无法刷新股票快照");
      } finally {
        setIsSnapshotLoading(false);
      }
    } catch (err) {
      setStockListError(err instanceof Error ? err.message : "更新基本信息失败");
    } finally {
      setIsRefreshingBasicInfo(false);
    }
  }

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
      priceDistribution?.stock ??
      financials?.stock ??
      daily?.stock ??
      weekly?.stock ??
      monthly?.stock,
    [activeListStock, activeSnapshot, priceDistribution, financials, daily, weekly, monthly]
  );
  const visibleStocks = isPickerExpanded ? stocks : stocks.slice(0, 8);
  const priceTone =
    activeSnapshot?.quote.change_percent === undefined || activeSnapshot.quote.change_percent === null
      ? undefined
      : activeSnapshot.quote.change_percent >= 0
        ? "up"
        : "down";
  const swIndustry = formatSwIndustry(stock);
  const swIndustryIndexCode = stock?.sw_l3_code || stock?.sw_l2_code || null;
  const swIndustryFallbackIndexCode =
    stock?.sw_l3_code && stock?.sw_l2_code && stock.sw_l3_code !== stock.sw_l2_code
      ? stock.sw_l2_code
      : null;

  return (
    <>
      <PageHeader title="股票详情" eyebrow="基础信息、财务趋势、价格分布、日 K、周 K 与月 K" />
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
                  disabled={!stock?.id || isRefreshingBasicInfo}
                  onClick={() => void handleRefreshBasicInfo()}
                  title="更新当前股票基本信息"
                  type="button"
                >
                  {isRefreshingBasicInfo ? "更新中" : "更新"}
                </button>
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
                    onClick={stock?.id ? () => setIsValuationOpen(true) : undefined}
                  />
                  <MetricItem
                    label="营收 TTM（净利润 TTM）"
                    value={`${formatMarketValue(stock.revenue_ttm)}（${formatMarketValue(stock.net_income_ttm)}）`}
                  />
                  <MetricItem
                    label="申万行业"
                    value={swIndustry}
                    onClick={swIndustryIndexCode ? () => setIndustryTrendIndexCode(swIndustryIndexCode) : undefined}
                    title={swIndustryIndexCode ? `查看 ${swIndustryIndexCode} 行业走势` : undefined}
                  />
                  <MetricItem
                    label="每股收益 TTM / 每股净资产"
                    value={joinPair(
                      formatNumber(stock.eps_ttm),
                      formatNumber(stock.book_value_per_share)
                    )}
                  />
                  <MetricItem label="基本面更新" value={formatDate(stock.fundamentals_updated_at)} />
                </dl>
                {basicInfoRefreshResult ? (
                  <div className="watchlist-meta">
                    <span>
                      来自 {basicInfoRefreshResult.source}，更新 {basicInfoRefreshResult.updated} 只，未变化{" "}
                      {basicInfoRefreshResult.unchanged} 只，未匹配 {basicInfoRefreshResult.missing} 只
                    </span>
                    {basicInfoRefreshResult.errors.map((item) => (
                      <strong key={`${item.source}-${item.error}`}>
                        {item.source}：{item.error}
                      </strong>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="empty-state">请选择一只股票</div>
            )}
            {snapshotError ? <p className="error-text">{snapshotError}</p> : null}
            {stockListError ? <p className="error-text">{stockListError}</p> : null}
          </section>

          <div className="kline-grid">
            <FinancialTrendChart
              financials={financials}
              isLoading={isFinancialsLoading}
              error={financialsError}
            />
            <PriceDistributionChart
              distribution={priceDistribution}
              currentPrice={activeSnapshot?.quote.price}
              selectedDays={priceDistributionDays}
              onSelectedDaysChange={setPriceDistributionDays}
              isLoading={isPriceDistributionLoading}
              error={priceDistributionError}
            />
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
      <StockValuationDialog stock={isValuationOpen ? stock ?? null : null} onClose={() => setIsValuationOpen(false)} />
      <IndustryTrendDialog
        indexCode={industryTrendIndexCode}
        fallbackIndexCode={swIndustryFallbackIndexCode}
        fallbackName={swIndustry}
        onClose={() => setIndustryTrendIndexCode(null)}
      />
    </>
  );
}
