import { useEffect, useMemo, useState, type FormEvent } from "react";
import { FilePenLine } from "lucide-react";
import { PageHeader } from "../components/PageHeader";
import { StockProfileDialog } from "../components/StockProfileDialog";
import {
  createStock,
  deleteStock,
  listStocks,
  lookupStock,
  refreshStockBasicInfo,
  sortStocksByAttentionLevel,
  type Stock,
  type StockBasicInfoRefreshResult,
  type StockCandidate
} from "../services/api";

type WatchlistPageProps = {
  onViewStock?: (stockId: number) => void;
};

const attentionLevelLabels: Record<NonNullable<Stock["attention_level"]>, string> = {
  low: "低",
  medium: "中",
  high: "高"
};

export function WatchlistPage({ onViewStock }: WatchlistPageProps) {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [query, setQuery] = useState("");
  const [candidate, setCandidate] = useState<StockCandidate | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isRefreshingBasicInfo, setIsRefreshingBasicInfo] = useState(false);
  const [refreshResult, setRefreshResult] = useState<StockBasicInfoRefreshResult | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [profileStock, setProfileStock] = useState<Stock | null>(null);

  async function loadStocks() {
    try {
      setError(null);
      setStocks(await listStocks());
    } catch (err) {
      setError(err instanceof Error ? err.message : "无法加载股票数据");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadStocks();
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    setError(null);
    try {
      setCandidate(await lookupStock(query));
    } catch (err) {
      setCandidate(null);
      setError(err instanceof Error ? err.message : "查找股票失败");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleConfirm() {
    if (!candidate) {
      return;
    }
    if (isCandidateInWatchlist) {
      return;
    }
    setIsSaving(true);
    setError(null);
    try {
      const saved = candidate.exists ? candidate : await createStock(candidate);
      setStocks((current) => {
        const withoutDuplicate = current.filter((stock) => stock.id !== saved.id);
        return sortStocksByAttentionLevel([saved, ...withoutDuplicate]);
      });
      setCandidate(null);
      setQuery("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存股票失败");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDelete(stock: Stock) {
    if (!stock.id) {
      return;
    }
    const isConfirmed = window.confirm(`确定要从关注池删除 ${stock.name}（${stock.ts_code}）吗？`);
    if (!isConfirmed) {
      return;
    }
    setDeletingId(stock.id);
    setError(null);
    try {
      await deleteStock(stock.id);
      setStocks((current) => current.filter((item) => item.id !== stock.id));
      setCandidate((current) => {
        if (!current) {
          return current;
        }
        if (current.id && current.id === stock.id) {
          return null;
        }
        return current.ts_code === stock.ts_code || current.symbol === stock.symbol ? null : current;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除股票失败");
    } finally {
      setDeletingId(null);
    }
  }

  async function handleRefreshBasicInfo() {
    setIsRefreshingBasicInfo(true);
    setRefreshResult(null);
    setError(null);
    try {
      const result = await refreshStockBasicInfo();
      setRefreshResult(result);
      await loadStocks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新基本信息失败");
    } finally {
      setIsRefreshingBasicInfo(false);
    }
  }

  const hasMissingBasicInfo = stocks.some((stock) => !stock.industry || !stock.area);
  const hasStaleBasicInfo = stocks.some((stock) => {
    if (!stock.updated_at) {
      return false;
    }
    return Date.now() - new Date(stock.updated_at).getTime() > 1000 * 60 * 60 * 24 * 30;
  });
  const isCandidateInWatchlist = useMemo(() => {
    if (!candidate) {
      return false;
    }
    if (candidate.exists) {
      return true;
    }
    return stocks.some((stock) => {
      if (candidate.id && stock.id === candidate.id) {
        return true;
      }
      return stock.ts_code === candidate.ts_code || stock.symbol === candidate.symbol;
    });
  }, [candidate, stocks]);
  const candidateStock = useMemo(() => {
    if (!candidate || !isCandidateInWatchlist) {
      return null;
    }
    return (
      stocks.find((stock) => {
        if (candidate.id && stock.id === candidate.id) {
          return true;
        }
        return stock.ts_code === candidate.ts_code || stock.symbol === candidate.symbol;
      }) ?? candidate
    );
  }, [candidate, isCandidateInWatchlist, stocks]);

  function renderStockActions(stock: Stock) {
    return (
      <>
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
        <button
          className="danger-button"
          disabled={!stock.id || deletingId === stock.id}
          onClick={() => void handleDelete(stock)}
          type="button"
        >
          {deletingId === stock.id ? "删除中" : "删除"}
        </button>
      </>
    );
  }

  return (
    <>
      <PageHeader title="关注池" eyebrow="股票分组、标签与 AI 分析方向" />
      <section className="panel form-panel">
        <div className="panel-title">
          <h2>新增股票信息</h2>
          <span>先查找解析，确认后保存</span>
        </div>
        <form className="stock-lookup-form" onSubmit={handleSubmit}>
          <label>
            股票名称或代码
            <input
              required
              placeholder="平安银行 / 000001 / 000001.SZ"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <button className="primary-button" disabled={isSaving} type="submit">
            {isSaving ? "查找中" : "查找股票"}
          </button>
        </form>
        {candidate ? (
          <article className="candidate-card">
            <div>
              <span>{candidate.exists ? "已存在" : "待确认"}</span>
              <strong>{candidate.name}</strong>
              <small>{candidate.ts_code} · {candidate.symbol}</small>
            </div>
            <dl>
              <div><dt>市场</dt><dd>{candidate.market}</dd></div>
              <div><dt>行业</dt><dd>{candidate.industry || "-"}</dd></div>
              <div><dt>地区</dt><dd>{candidate.area || "-"}</dd></div>
            </dl>
            <div className="candidate-actions">
              {candidateStock ? (
                renderStockActions(candidateStock)
              ) : (
                <>
                  <button className="secondary-button" type="button" onClick={() => setCandidate(null)}>
                    取消
                  </button>
                  <button className="primary-button" disabled={isSaving} type="button" onClick={handleConfirm}>
                    确认添加
                  </button>
                </>
              )}
            </div>
          </article>
        ) : null}
        {error ? <p className="error-text">{error}</p> : null}
      </section>
      <section className="panel">
        <div className="panel-title">
          <h2>股票列表</h2>
          <button
            className="secondary-button"
            disabled={isRefreshingBasicInfo || stocks.length === 0}
            onClick={() => void handleRefreshBasicInfo()}
            type="button"
          >
            {isRefreshingBasicInfo ? "更新中" : "更新基本信息"}
          </button>
        </div>
        <div className="watchlist-meta">
          <span>{isLoading ? "加载中" : `${stocks.length} 条记录`}</span>
          {hasMissingBasicInfo ? <strong>有股票缺少行业或地区信息，建议更新基本信息。</strong> : null}
          {!hasMissingBasicInfo && hasStaleBasicInfo ? (
            <strong>部分基本信息超过 30 天未更新，建议刷新。</strong>
          ) : null}
          {refreshResult ? (
            <span>
              来自 {refreshResult.source}，更新 {refreshResult.updated} 只，未变化{" "}
              {refreshResult.unchanged} 只，未匹配 {refreshResult.missing} 只
            </span>
          ) : null}
          {refreshResult?.errors.map((item) => (
            <strong key={`${item.source}-${item.error}`}>
              {item.source}：{item.error}
            </strong>
          ))}
        </div>
        <table>
          <thead>
            <tr>
              <th>名称</th>
              <th>关注级别</th>
              <th>关注类型</th>
              <th>行业</th>
              <th>地区</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {stocks.map((stock) => (
              <tr key={stock.id ?? stock.ts_code}>
                <td><strong>{stock.name}</strong><span>{stock.ts_code}</span></td>
                <td>{attentionLevelLabels[stock.attention_level ?? "medium"]}</td>
                <td>{stock.focus_type || "-"}</td>
                <td>{stock.industry || "-"}</td>
                <td>{stock.area || "-"}</td>
                <td>{renderStockActions(stock)}</td>
              </tr>
            ))}
            {!isLoading && stocks.length === 0 ? (
              <tr>
                <td colSpan={6}>暂无股票数据，可以先添加一只股票。</td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </section>
      <StockProfileDialog
        stock={profileStock}
        onClose={() => {
          setProfileStock(null);
          void loadStocks();
        }}
      />
    </>
  );
}
