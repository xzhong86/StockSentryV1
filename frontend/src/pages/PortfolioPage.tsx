import { FilePenLine } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { StockProfileDialog } from "../components/StockProfileDialog";
import { listPortfolioStocks, type PortfolioStock } from "../services/api";

type PortfolioSortKey = "profitLossPct" | "profitLoss" | "holdingAmount";
type PortfolioPageProps = {
  onViewStock?: (stockId: number) => void;
};
type PortfolioSummary = {
  totalAmount: number;
  totalProfitLoss: number;
  totalProfitLossPct: number | null;
};

function formatNumber(value?: number | null, digits = 2) {
  return typeof value === "number" ? value.toFixed(digits) : "-";
}

function formatPercent(value?: number | null) {
  return typeof value === "number" ? `${value.toFixed(2)}%` : "-";
}

function getProfitLossPct(stock: PortfolioStock) {
  if (typeof stock.profit_loss_pct === "number") {
    return stock.profit_loss_pct;
  }
  if (stock.current_price == null || stock.average_cost <= 0) {
    return null;
  }
  return ((stock.current_price - stock.average_cost) / stock.average_cost) * 100;
}

function getProfitLoss(stock: PortfolioStock) {
  if (typeof stock.profit_loss === "number") {
    return stock.profit_loss;
  }
  if (stock.current_price == null || stock.quantity <= 0) {
    return null;
  }
  return (stock.current_price - stock.average_cost) * stock.quantity;
}

function getHoldingAmount(stock: PortfolioStock) {
  const price = stock.current_price ?? stock.average_cost;
  return stock.quantity > 0 && price > 0 ? stock.quantity * price : null;
}

function getCostAmount(stock: PortfolioStock) {
  return stock.quantity > 0 && stock.average_cost > 0 ? stock.quantity * stock.average_cost : 0;
}

function sortPortfolioStocks(stocks: PortfolioStock[], sortKey: PortfolioSortKey) {
  return [...stocks].sort((left, right) => {
    const leftValue = getSortValue(left, sortKey);
    const rightValue = getSortValue(right, sortKey);
    if (leftValue === rightValue) {
      return left.name.localeCompare(right.name, "zh-Hans-CN");
    }
    return rightValue - leftValue;
  });
}

function getSortValue(stock: PortfolioStock, sortKey: PortfolioSortKey) {
  if (sortKey === "profitLossPct") {
    return getProfitLossPct(stock) ?? Number.NEGATIVE_INFINITY;
  }
  if (sortKey === "profitLoss") {
    return getProfitLoss(stock) ?? Number.NEGATIVE_INFINITY;
  }
  return getHoldingAmount(stock) ?? Number.NEGATIVE_INFINITY;
}

function summarizePortfolio(stocks: PortfolioStock[]): PortfolioSummary {
  const totalAmount = stocks.reduce((sum, stock) => sum + (getHoldingAmount(stock) ?? 0), 0);
  const totalProfitLoss = stocks.reduce((sum, stock) => sum + (getProfitLoss(stock) ?? 0), 0);
  const totalCost = stocks.reduce((sum, stock) => sum + getCostAmount(stock), 0);
  return {
    totalAmount,
    totalProfitLoss,
    totalProfitLossPct: totalCost > 0 ? (totalProfitLoss / totalCost) * 100 : null
  };
}

export function PortfolioPage({ onViewStock }: PortfolioPageProps) {
  const [stocks, setStocks] = useState<PortfolioStock[]>([]);
  const [profileStock, setProfileStock] = useState<PortfolioStock | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [sortKey, setSortKey] = useState<PortfolioSortKey>("holdingAmount");
  const [isRealtimeEnabled, setIsRealtimeEnabled] = useState(false);

  async function loadPortfolioStocks() {
    try {
      setIsLoading(true);
      setError(null);
      setStocks(await listPortfolioStocks(isRealtimeEnabled));
    } catch (err) {
      setError(err instanceof Error ? err.message : "无法加载持仓数据");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadPortfolioStocks();
  }, [isRealtimeEnabled]);

  const currentHoldings = useMemo(
    () => sortPortfolioStocks(stocks.filter((stock) => !stock.is_past_holding), sortKey),
    [stocks, sortKey]
  );
  const pastHoldings = useMemo(
    () => sortPortfolioStocks(stocks.filter((stock) => stock.is_past_holding), sortKey),
    [stocks, sortKey]
  );
  const portfolioSummary = useMemo(
    () => summarizePortfolio(stocks.filter((stock) => !stock.is_past_holding)),
    [stocks]
  );

  function renderRows(items: PortfolioStock[], emptyText: string) {
    if (!isLoading && items.length === 0) {
      return (
        <tr>
          <td colSpan={9}>{emptyText}</td>
        </tr>
      );
    }

    return items.map((stock) => {
      const profitLossPct = getProfitLossPct(stock);
      const profitLoss = getProfitLoss(stock);
      const holdingAmount = getHoldingAmount(stock);
      return (
        <tr key={stock.id ?? stock.ts_code}>
          <td>
            <strong>{stock.name}</strong>
            <span>{stock.ts_code}</span>
          </td>
          <td>{formatNumber(stock.current_price)}</td>
          <td>{formatNumber(stock.average_cost)}</td>
          <td className={(profitLossPct ?? 0) >= 0 ? "up" : "down"}>{formatPercent(profitLossPct)}</td>
          <td className={(profitLoss ?? 0) >= 0 ? "up" : "down"}>{formatNumber(profitLoss, 0)}</td>
          <td>{formatNumber(holdingAmount, 0)}</td>
          <td>{stock.broker || "-"}</td>
          <td>{stock.trade_strategy || "-"}</td>
          <td>
            <button
              className="secondary-button table-action"
              disabled={!stock.id}
              title="查看和编辑股票信息"
              onClick={() => setProfileStock(stock)}
              type="button"
            >
              <FilePenLine size={15} />
              信息
            </button>
            <button
              className="secondary-button table-action"
              disabled={!stock.id}
              onClick={() => stock.id && onViewStock?.(stock.id)}
              type="button"
            >
              查看
            </button>
          </td>
        </tr>
      );
    });
  }

  return (
    <>
      <PageHeader
        title="持仓"
        eyebrow="成本、盈亏与手动交易记录"
        rightSlot={
          <div className="portfolio-summary">
            <span>
              总收益率
              <strong className={(portfolioSummary.totalProfitLossPct ?? 0) >= 0 ? "up" : "down"}>
                {formatPercent(portfolioSummary.totalProfitLossPct)}
              </strong>
            </span>
            <span>
              总盈亏额
              <strong className={portfolioSummary.totalProfitLoss >= 0 ? "up" : "down"}>
                {formatNumber(portfolioSummary.totalProfitLoss, 0)}
              </strong>
            </span>
            <span>
              总持仓金额
              <strong>{formatNumber(portfolioSummary.totalAmount, 0)}</strong>
            </span>
          </div>
        }
      />
      <section className="panel">
        <div className="panel-title">
          <h2>当前持仓</h2>
          <div className="portfolio-table-controls">
            <label className="realtime-switch">
              <span>实时</span>
              <input
                checked={isRealtimeEnabled}
                onChange={(event) => setIsRealtimeEnabled(event.target.checked)}
                type="checkbox"
              />
              <span className="realtime-switch-track" aria-hidden="true" />
            </label>
            <label className="table-sort-control">
              排序
              <select value={sortKey} onChange={(event) => setSortKey(event.target.value as PortfolioSortKey)}>
                <option value="holdingAmount">持仓金额</option>
                <option value="profitLoss">浮动盈亏</option>
                <option value="profitLossPct">收益率</option>
              </select>
            </label>
          </div>
        </div>
        <div className="watchlist-meta">
          <span>{isLoading ? "加载中" : `${currentHoldings.length} 条当前持仓`}</span>
        </div>
        {error ? <p className="error-text">{error}</p> : null}
        <table>
          <thead>
            <tr>
              <th>股票</th>
              <th>现价</th>
              <th>成本</th>
              <th>收益率</th>
              <th>浮动盈亏</th>
              <th>持仓金额</th>
              <th>所在券商</th>
              <th>交易策略</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {renderRows(currentHoldings, "暂无当前持仓。")}
          </tbody>
        </table>
      </section>
      <section className="panel portfolio-history-panel">
        <div className="panel-title">
          <h2>曾经持仓</h2>
          <span>{isLoading ? "加载中" : `${pastHoldings.length} 条记录`}</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>股票</th>
              <th>现价</th>
              <th>成本</th>
              <th>收益率</th>
              <th>浮动盈亏</th>
              <th>持仓金额</th>
              <th>所在券商</th>
              <th>交易策略</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {renderRows(pastHoldings, "暂无曾经持仓记录。")}
          </tbody>
        </table>
      </section>
      <StockProfileDialog
        initialSection="holding"
        stock={profileStock}
        onClose={() => {
          setProfileStock(null);
          void loadPortfolioStocks();
        }}
      />
    </>
  );
}
