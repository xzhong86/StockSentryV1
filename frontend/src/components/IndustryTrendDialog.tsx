import { useEffect, useState } from "react";
import { X } from "lucide-react";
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
import {
  getIndustryIndexTrend,
  type IndustryIndexBasic,
  type IndustryIndexTrend,
  type KlinePoint
} from "../services/api";

type IndustryTrendDialogProps = {
  indexCode: string | null;
  fallbackIndexCode?: string | null;
  fallbackName?: string | null;
  onClose: () => void;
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

function infoValue(value?: string | number | null) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  return typeof value === "number" ? formatNumber(value) : value;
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

function IndustryInfoGrid({ index }: { index: IndustryIndexBasic }) {
  const items = [
    ["指数名称", index.name],
    ["指数全称", index.fullname],
    ["市场/类型", [index.market, index.index_type].filter(Boolean).join(" / ")],
    ["发布方", index.publisher],
    ["类别", index.category],
    ["基日/基点", `${formatDate(index.base_date)} / ${formatNumber(index.base_point)}`],
    ["上市日期", formatDate(index.list_date)],
    ["权重规则", index.weight_rule]
  ];

  return (
    <dl className="industry-index-meta-grid">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{infoValue(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function IndustryTrendDialog({ indexCode, fallbackIndexCode, fallbackName, onClose }: IndustryTrendDialogProps) {
  const [trend, setTrend] = useState<IndustryIndexTrend | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (!indexCode) {
      return;
    }
    let isCancelled = false;
    setTrend(null);
    setError(null);
    setIsLoading(true);
    const normalizedFallbackCode = fallbackIndexCode?.trim() || null;
    void getIndustryIndexTrend(indexCode)
      .then((nextTrend) => {
        if (nextTrend.points.length > 0 || !normalizedFallbackCode || normalizedFallbackCode === indexCode) {
          return nextTrend;
        }
        return getIndustryIndexTrend(normalizedFallbackCode);
      })
      .then((nextTrend) => {
        if (!isCancelled) {
          setTrend(nextTrend);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setError(err instanceof Error ? err.message : "无法加载行业走势");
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
  }, [fallbackIndexCode, indexCode]);

  if (!indexCode) {
    return null;
  }

  const index = trend?.index;
  const points = trend?.points ?? [];
  const displayCode = index?.ts_code || indexCode;
  const title = index?.name || fallbackName || indexCode;

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog industry-trend-dialog" role="dialog" aria-modal="true" aria-label="行业走势窗口">
        <header className="dialog-header">
          <div>
            <h2>行业走势窗口</h2>
            <span>
              {title} · {displayCode} · {isLoading ? "加载中" : trend ? `${trend.source} · ${points.length} 条` : error ? "加载失败" : "等待数据"}
            </span>
          </div>
          <button className="icon-button" onClick={onClose} title="关闭" type="button">
            <X size={18} />
          </button>
        </header>

        <div className="stock-profile-content industry-trend-content">
          {error ? <p className="error-text dialog-error">{error}</p> : null}
          {index ? <IndustryInfoGrid index={index} /> : null}
          {index?.desc ? <p className="industry-index-desc">{index.desc}</p> : null}
          <section className="panel industry-kline-panel">
            <div className="panel-title">
              <h2>过去两年周 K 线</h2>
              <span>{isLoading ? "加载中" : trend ? `${trend.period} · ${points.length} 条` : "等待数据"}</span>
            </div>
            <div className="industry-kline-chart">
              {isLoading ? (
                <div className="empty-state">加载中</div>
              ) : points.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={points}>
                    <CartesianGrid stroke="#edf0ea" vertical={false} />
                    <XAxis dataKey="trade_date" minTickGap={36} tick={{ fontSize: 12 }} />
                    <YAxis yAxisId="price" domain={["dataMin", "dataMax"]} tick={{ fontSize: 12 }} />
                    <YAxis yAxisId="volume" orientation="right" hide />
                    <Tooltip content={<KlineTooltip />} />
                    <Bar yAxisId="volume" dataKey="volume" fill="#d7decd" barSize={5} />
                    <Line yAxisId="price" type="monotone" dataKey="close" dot={false} stroke="#245c45" strokeWidth={2} />
                    <Line yAxisId="price" type="monotone" dataKey="high" dot={false} stroke="#b85b38" strokeDasharray="3 4" strokeWidth={1} />
                    <Line yAxisId="price" type="monotone" dataKey="low" dot={false} stroke="#4b7c9e" strokeDasharray="3 4" strokeWidth={1} />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="empty-state">{error || "暂无行业指数周线数据"}</div>
              )}
            </div>
          </section>
        </div>
      </section>
    </div>
  );
}
