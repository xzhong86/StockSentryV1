import { Activity, Bell, CheckCircle2, CircleAlert, Database, Loader2, Play } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import {
  listStocks,
  runBarkNotificationDebug,
  runDataFetchDebug,
  type BarkDebugResult,
  type DataFetchDebugResult,
  type DataFetchDebugTest,
  type Stock
} from "../services/api";

const cacheStatusLabels: Record<DataFetchDebugTest["cache_status"], string> = {
  hit: "cache 命中",
  miss: "cache 未命中",
  failed: "cache 异常",
  not_applicable: "不使用 cache"
};

function formatLatency(value: number) {
  if (value >= 1000) {
    return `${(value / 1000).toLocaleString("zh-CN", { maximumFractionDigits: 2 })} s`;
  }
  return `${value.toLocaleString("zh-CN", { maximumFractionDigits: 0 })} ms`;
}

function getCacheTone(status: DataFetchDebugTest["cache_status"]) {
  if (status === "hit" || status === "not_applicable") {
    return "ready";
  }
  if (status === "miss") {
    return "warning";
  }
  return "missing";
}

export function DebugPage() {
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [selectedStockId, setSelectedStockId] = useState<number | null>(null);
  const [days, setDays] = useState(30);
  const [result, setResult] = useState<DataFetchDebugResult | null>(null);
  const [barkResult, setBarkResult] = useState<BarkDebugResult | null>(null);
  const [isLoadingStocks, setIsLoadingStocks] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [isSendingBark, setIsSendingBark] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    listStocks()
      .then((items) => {
        if (!isMounted) {
          return;
        }
        setStocks(items);
        setSelectedStockId(items[0]?.id ?? null);
      })
      .catch((err: Error) => {
        if (isMounted) {
          setError(err.message);
        }
      })
      .finally(() => {
        if (isMounted) {
          setIsLoadingStocks(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  async function handleRun() {
    setIsRunning(true);
    setError(null);
    try {
      setResult(await runDataFetchDebug(selectedStockId, days));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "数据获取调试失败");
    } finally {
      setIsRunning(false);
    }
  }

  async function handleBarkTest() {
    setIsSendingBark(true);
    setBarkResult(null);
    setError(null);
    try {
      setBarkResult(await runBarkNotificationDebug());
    } catch (err) {
      setBarkResult({
        ok: false,
        sent: false,
        title: "StockSentry Bark 测试",
        message: "",
        error: err instanceof Error ? err.message : "Bark 测试通知发送失败"
      });
    } finally {
      setIsSendingBark(false);
    }
  }

  const summary = useMemo(() => {
    if (!result) {
      return { total: 0, passed: 0, cacheHits: 0, averageLatency: 0 };
    }
    const attempts = result.tests.flatMap((test) => test.attempts);
    const totalLatency = attempts.reduce((sum, attempt) => sum + attempt.latency_ms, 0);
    return {
      total: result.tests.length,
      passed: result.tests.filter((test) => test.ok).length,
      cacheHits: result.tests.filter((test) => test.cache_status === "hit").length,
      averageLatency: attempts.length ? totalLatency / attempts.length : 0
    };
  }, [result]);

  return (
    <>
      <PageHeader title="调试" eyebrow="数据源接口、请求延迟与缓存机制检查" />
      <section className="panel debug-control-panel">
        <div className="panel-title">
          <h2>数据获取测试</h2>
          <span>{result ? `${result.stock.name} · ${result.range.days} 天` : "选择股票后运行"}</span>
        </div>
        <div className="debug-controls">
          <label>
            测试股票
            <select
              disabled={isLoadingStocks || isRunning || stocks.length === 0}
              value={selectedStockId ?? ""}
              onChange={(event) => setSelectedStockId(Number(event.target.value))}
            >
              {stocks.map((stock) => (
                <option key={stock.id ?? stock.ts_code} value={stock.id}>
                  {stock.name} · {stock.ts_code}
                </option>
              ))}
            </select>
          </label>
          <label>
            行情区间
            <select
              disabled={isRunning}
              value={days}
              onChange={(event) => setDays(Number(event.target.value))}
            >
              <option value={7}>近 7 天</option>
              <option value={30}>近 30 天</option>
              <option value={90}>近 90 天</option>
              <option value={183}>近 183 天</option>
              <option value={370}>近 370 天</option>
            </select>
          </label>
          <button
            className="primary-button debug-run-button"
            disabled={isLoadingStocks || isRunning || stocks.length === 0}
            type="button"
            onClick={() => void handleRun()}
          >
            {isRunning ? <Loader2 size={16} /> : <Play size={16} />}
            {isRunning ? "测试中" : "运行测试"}
          </button>
        </div>
        {stocks.length === 0 && !isLoadingStocks ? (
          <p className="error-text">暂无股票，请先在关注池添加股票后再运行调试。</p>
        ) : null}
        {error ? <p className="error-text">{error}</p> : null}
      </section>

      <section className="panel debug-control-panel">
        <div className="panel-title">
          <h2>Bark 通知测试</h2>
          <span>{barkResult ? (barkResult.sent ? "已发送" : "未发送") : "按当前通知配置发送"}</span>
        </div>
        <div className="debug-controls">
          <button
            className="primary-button debug-run-button"
            disabled={isSendingBark}
            type="button"
            onClick={() => void handleBarkTest()}
          >
            {isSendingBark ? <Loader2 size={16} /> : <Bell size={16} />}
            {isSendingBark ? "发送中" : "发送测试通知"}
          </button>
        </div>
        {barkResult ? (
          <div className={`config-state ${barkResult.ok ? "ready" : "missing"}`}>
            {barkResult.ok ? <CheckCircle2 size={18} /> : <CircleAlert size={18} />}
            <span>{barkResult.ok ? "Bark 测试通知已发送" : barkResult.error || "Bark 测试通知未发送"}</span>
          </div>
        ) : null}
      </section>

      {result ? (
        <>
          <section className="metric-grid debug-summary-grid">
            <div className="metric-card">
              <span>测试项</span>
              <strong>{summary.total}</strong>
            </div>
            <div className="metric-card good">
              <span>通过</span>
              <strong>{summary.passed}</strong>
            </div>
            <div className="metric-card">
              <span>cache 命中项</span>
              <strong>{summary.cacheHits}</strong>
            </div>
            <div className="metric-card">
              <span>平均延迟</span>
              <strong>{formatLatency(summary.averageLatency)}</strong>
            </div>
          </section>

          <section className="debug-test-grid">
            {result.tests.map((test) => (
              <article className="panel debug-test-card" key={test.key}>
                <div className="panel-title">
                  <h2>{test.label}</h2>
                  <span className={`debug-status ${test.ok ? "ready" : "missing"}`}>
                    {test.ok ? <CheckCircle2 size={16} /> : <CircleAlert size={16} />}
                    {test.ok ? "成功" : "异常"}
                  </span>
                </div>
                <div className="debug-cache-row">
                  <span className={`debug-status ${getCacheTone(test.cache_status)}`}>
                    <Database size={16} />
                    {cacheStatusLabels[test.cache_status]}
                  </span>
                  <span>{test.cache_expected ? "重复调用检查 cache" : "单次接口连通检查"}</span>
                </div>
                <div className="debug-attempt-list">
                  {test.attempts.map((attempt) => (
                    <div className="debug-attempt-row" key={attempt.attempt}>
                      <span className="debug-attempt-title">
                        <Activity size={15} />
                        第 {attempt.attempt} 次
                      </span>
                      <strong>{formatLatency(attempt.latency_ms)}</strong>
                      <span>{attempt.source}</span>
                      <span>{attempt.record_count ?? "-"} 条</span>
                      <span className={`debug-status ${attempt.ok ? "ready" : "missing"}`}>
                        {attempt.ok ? "成功" : "失败"}
                      </span>
                      {attempt.error ? <small>{attempt.error}</small> : null}
                      {attempt.errors.map((item) => (
                        <small key={`${item.source}-${item.error}`}>
                          {item.source}：{item.error}
                        </small>
                      ))}
                    </div>
                  ))}
                </div>
              </article>
            ))}
          </section>
        </>
      ) : (
        <section className="panel">
          <div className="empty-state">运行测试后会显示接口耗时、数据源与 cache 状态</div>
        </section>
      )}
    </>
  );
}
