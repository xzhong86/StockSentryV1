import { FormEvent, useEffect, useMemo, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import {
  AlertRule,
  AlertScanResult,
  createAlertRule,
  deleteAlertRule,
  listAlertRules,
  listStocks,
  scanAlerts,
  Stock,
  updateAlertRule
} from "../services/api";

type RuleForm = {
  stockId: string;
  ruleType: "price_above" | "price_below" | "percent_change_abs";
  threshold: string;
};

const emptyRuleForm: RuleForm = {
  stockId: "",
  ruleType: "price_above",
  threshold: ""
};

const ruleLabels: Record<string, string> = {
  price_above: "高于价格",
  price_below: "低于价格",
  percent_change_abs: "涨跌幅异动",
  strategy_distance: "接近策略价"
};

export function MonitorPage() {
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [stocks, setStocks] = useState<Stock[]>([]);
  const [form, setForm] = useState<RuleForm>(emptyRuleForm);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isScanning, setIsScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scanResult, setScanResult] = useState<AlertScanResult | null>(null);

  const selectedRuleLabel = useMemo(() => {
    return form.ruleType === "percent_change_abs" ? "阈值（%）" : "提醒价格";
  }, [form.ruleType]);

  async function loadData() {
    setIsLoading(true);
    setError(null);
    try {
      const [nextRules, nextStocks] = await Promise.all([
        listAlertRules(),
        listStocks()
      ]);
      setRules(nextRules);
      setStocks(nextStocks);
      setForm((current) => ({
        ...current,
        stockId: current.stockId || (nextStocks[0]?.id ? String(nextStocks[0].id) : "")
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载监控数据失败");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleCreateRule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const stockId = Number(form.stockId);
    const threshold = Number(form.threshold);
    if (!stockId || Number.isNaN(threshold) || threshold <= 0) {
      setError("请选择股票并输入有效阈值");
      return;
    }

    setIsSaving(true);
    setError(null);
    try {
      await createAlertRule({
        stock_id: stockId,
        rule_type: form.ruleType,
        threshold,
        params: { cooldown_minutes: 240 },
        notify_email: false
      });
      setForm((current) => ({ ...emptyRuleForm, stockId: current.stockId }));
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存监控规则失败");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleToggleRule(rule: AlertRule) {
    setError(null);
    try {
      const nextRule = await updateAlertRule(rule.id, { enabled: !rule.enabled });
      setRules((current) => current.map((item) => (item.id === rule.id ? nextRule : item)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新监控规则失败");
    }
  }

  async function handleDeleteRule(ruleId: number) {
    setError(null);
    try {
      await deleteAlertRule(ruleId);
      setRules((current) => current.filter((rule) => rule.id !== ruleId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除监控规则失败");
    }
  }

  async function handleScan() {
    setIsScanning(true);
    setError(null);
    try {
      const result = await scanAlerts(true);
      setScanResult(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "运行监控检测失败");
    } finally {
      setIsScanning(false);
    }
  }

  return (
    <>
      <PageHeader
        title="监控"
        eyebrow="异动条件、价格阈值与策略触发检测"
        rightSlot={
          <button className="primary-button" disabled={isScanning} onClick={handleScan} type="button">
            {isScanning ? "检测中" : "立即检测"}
          </button>
        }
      />

      <section className="panel form-panel">
        <div className="panel-title">
          <h2>添加规则</h2>
          <span>触发后会写入提醒历史，并在配置 Bark 时推送通知</span>
        </div>
        <form className="alert-rule-form" onSubmit={handleCreateRule}>
          <label>
            股票
            <select
              disabled={isLoading || stocks.length === 0}
              value={form.stockId}
              onChange={(event) => setForm((current) => ({ ...current, stockId: event.target.value }))}
            >
              {stocks.map((stock) => (
                <option key={stock.id ?? stock.ts_code} value={stock.id}>
                  {stock.name} · {stock.ts_code}
                </option>
              ))}
            </select>
          </label>
          <label>
            类型
            <select
              value={form.ruleType}
              onChange={(event) => setForm((current) => ({ ...current, ruleType: event.target.value as RuleForm["ruleType"] }))}
            >
              <option value="price_above">高于价格</option>
              <option value="price_below">低于价格</option>
              <option value="percent_change_abs">涨跌幅异动</option>
            </select>
          </label>
          <label>
            {selectedRuleLabel}
            <input
              min="0"
              step="0.01"
              type="number"
              value={form.threshold}
              onChange={(event) => setForm((current) => ({ ...current, threshold: event.target.value }))}
            />
          </label>
          <button className="primary-button" disabled={isSaving || stocks.length === 0} type="submit">
            {isSaving ? "保存中" : "添加规则"}
          </button>
        </form>
        {stocks.length === 0 && !isLoading ? <div className="empty-state">关注池暂无股票，先添加股票后再配置监控</div> : null}
        {error ? <div className="error-text">{error}</div> : null}
      </section>

      {scanResult ? (
        <section className="panel alert-scan-summary">
          <span>数据源 {scanResult.source}</span>
          <strong>新增 {scanResult.created_events.length} 条提醒</strong>
          <span>检查规则 {scanResult.checked_rules} 条，策略 {scanResult.checked_strategies} 条，去重 {scanResult.skipped_duplicates} 条</span>
        </section>
      ) : null}

      <section className="panel">
        <div className="panel-title">
          <h2>监控规则</h2>
          <span>{rules.length} 条</span>
        </div>
        <div className="alert-rule-list">
          {rules.map((rule) => (
            <article className="alert-rule-card" key={rule.id}>
              <div>
                <strong>{rule.stock?.name ?? "全局规则"}</strong>
                <span>{rule.stock?.ts_code ?? "全部股票"} · {ruleLabels[rule.rule_type] ?? rule.rule_type}</span>
              </div>
              <div>
                <strong>{formatRuleThreshold(rule)}</strong>
                <span>{rule.enabled ? "检测中" : "已停用"}</span>
              </div>
              <div className="alert-rule-actions">
                <button className="secondary-button table-action" onClick={() => void handleToggleRule(rule)} type="button">
                  {rule.enabled ? "停用" : "启用"}
                </button>
                <button className="danger-button" onClick={() => void handleDeleteRule(rule.id)} type="button">
                  删除
                </button>
              </div>
            </article>
          ))}
          {rules.length === 0 && !isLoading ? <div className="empty-state">暂无监控规则</div> : null}
          {isLoading ? <div className="empty-state">加载中</div> : null}
        </div>
      </section>
    </>
  );
}

function formatRuleThreshold(rule: AlertRule) {
  if (rule.threshold == null) {
    return "-";
  }
  if (rule.rule_type === "percent_change_abs" || rule.rule_type === "strategy_distance") {
    return `${rule.threshold.toFixed(2)}%`;
  }
  return rule.threshold.toFixed(2);
}
