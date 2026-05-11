import { useEffect, useMemo, useState } from "react";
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
import {
  getStockHistory,
  listStocks,
  type KlinePoint,
  type Stock,
  type StockHistory
} from "../services/api";

type StockDetailPageProps = {
  selectedStockId?: number | null;
};

function formatNumber(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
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

function KlineChart({ title, history }: { title: string; history: StockHistory | null }) {
  const data = history?.points ?? [];
  return (
    <section className="panel">
      <div className="panel-title">
        <h2>{title}</h2>
        <span>{history ? `${history.source} · ${data.length} 条` : "等待选择股票"}</span>
      </div>
      <div className="kline-chart">
        {data.length > 0 ? (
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
          <div className="empty-state">暂无历史行情数据</div>
        )}
      </div>
    </section>
  );
}

export function StockDetailPage({ selectedStockId }: StockDetailPageProps) {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [activeStockId, setActiveStockId] = useState<number | null>(selectedStockId ?? null);
  const [isPickerExpanded, setIsPickerExpanded] = useState(false);
  const [daily, setDaily] = useState<StockHistory | null>(null);
  const [weekly, setWeekly] = useState<StockHistory | null>(null);
  const [monthly, setMonthly] = useState<StockHistory | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    void listStocks()
      .then((items) => {
        setStocks(items);
        if (!activeStockId && items[0]?.id) {
          setActiveStockId(items[0].id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "无法加载股票列表"));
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
    setIsLoading(true);
    setError(null);
    Promise.all([
      getStockHistory(activeStockId, "daily"),
      getStockHistory(activeStockId, "weekly"),
      getStockHistory(activeStockId, "monthly")
    ])
      .then(([dailyHistory, weeklyHistory, monthlyHistory]) => {
        setDaily(dailyHistory);
        setWeekly(weeklyHistory);
        setMonthly(monthlyHistory);
      })
      .catch((err) => {
        setDaily(null);
        setWeekly(null);
        setMonthly(null);
        setError(err instanceof Error ? err.message : "无法加载股票详情");
      })
      .finally(() => setIsLoading(false));
  }, [activeStockId]);

  const stock = useMemo(
    () => stocks.find((item) => item.id === activeStockId) ?? daily?.stock ?? weekly?.stock ?? monthly?.stock,
    [stocks, activeStockId, daily, weekly, monthly]
  );
  const visibleStocks = isPickerExpanded ? stocks : stocks.slice(0, 8);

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
          <section className="panel">
            <div className="panel-title">
              <h2>基本信息</h2>
              <span>{isLoading ? "加载中" : "历史行情，不含实时价格"}</span>
            </div>
            {stock ? (
              <dl className="stock-meta-grid">
                <div><dt>名称</dt><dd>{stock.name}</dd></div>
                <div><dt>Tushare 代码</dt><dd>{stock.ts_code}</dd></div>
                <div><dt>股票代码</dt><dd>{stock.symbol}</dd></div>
                <div><dt>市场</dt><dd>{stock.market}</dd></div>
                <div><dt>行业</dt><dd>{stock.industry || "-"}</dd></div>
                <div><dt>地区</dt><dd>{stock.area || "-"}</dd></div>
              </dl>
            ) : (
              <div className="empty-state">请选择一只股票</div>
            )}
            {error ? <p className="error-text">{error}</p> : null}
          </section>

          <div className="kline-grid">
            <KlineChart title="过去六个月日 K 线" history={daily} />
            <KlineChart title="过去两年周 K 线" history={weekly} />
            <KlineChart title="过去十年月 K 线" history={monthly} />
          </div>
        </div>
      </section>
    </>
  );
}
