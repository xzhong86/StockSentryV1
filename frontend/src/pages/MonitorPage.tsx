import { useEffect, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import {
  AlertScanResult,
  getMonitorSetting,
  listMonitorFocus,
  listMonitorRuns,
  MonitorFocus,
  MonitorRun,
  MonitorSetting,
  scanAlerts,
  updateMonitorSetting
} from "../services/api";

const severityLabels: Record<string, string> = {
  info: "信息",
  watch: "关注",
  warning: "异常",
  critical: "紧急"
};

const builtinRules = [
  {
    key: "holding_cost_deviation",
    name: "持仓成本偏离",
    scope: "持仓",
    holdingRule: true,
    params: ["holding_cost_drop_pct", "holding_cost_rise_pct"],
    description: "当持仓股票相对平均成本下跌或上涨超过阈值时触发，用于识别需要复核的亏损扩大或盈利扩大。"
  },
  {
    key: "consecutive_move",
    name: "连续涨跌",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["consecutive_days"],
    description: "当目标股票组中的股票连续上涨或下跌达到设定交易日数量时触发，用于识别短期趋势延续。"
  },
  {
    key: "new_extreme",
    name: "阶段高低点",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["holding_extreme_windows"],
    description: "当目标股票组中的股票创近一周、两周或四周新高新低时触发，用于识别价格区间突破。"
  },
  {
    key: "watchlist_new_low",
    name: "关注池阶段新低",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["watchlist_new_low_windows"],
    description: "当目标股票组中的股票创近一月、三月或六月新低时触发，用于发现低位机会或关注逻辑失效。"
  }
];

const parameterLabels: Record<string, string> = {
  cooldown_minutes: "冷却时间",
  focus_score_threshold: "重点关注分数线",
  holding_cost_drop_pct: "成本下跌阈值",
  holding_cost_rise_pct: "成本上涨阈值",
  consecutive_days: "连续涨跌天数",
  holding_extreme_windows: "阶段高低点窗口",
  watchlist_new_low_windows: "关注池新低窗口",
  history_lookback_days: "历史行情回看",
  ai_summary_enabled: "AI 整合摘要",
  rule_target_groups: "规则适用股票组"
};

const globalParameterKeys = [
  "cooldown_minutes",
  "focus_score_threshold",
  "history_lookback_days",
  "ai_summary_enabled"
];

const targetGroups = [
  {
    key: "holding",
    label: "持仓股票",
    description: "当前持仓数量大于 0 的股票"
  },
  {
    key: "all_watchlist",
    label: "所有关注股票",
    description: "关注池中的全部股票"
  },
  {
    key: "high_attention",
    label: "高关注股票",
    description: "关注等级为高的股票"
  },
  {
    key: "medium_high_attention",
    label: "中高关注股票",
    description: "关注等级为中或高的股票"
  }
];

const focusScoreFormula = [
  "单条触发有基础分：成本偏离、连续涨跌、阶段高低点会按幅度、天数或跨度提高分数。",
  "同一股票多条触发会叠加数量加分，每条 8 分，最多 30 分。",
  "出现 Warning 加 6 分，出现 Critical 加 12 分。",
  "最终分数封顶 100，达到重点关注分数线后进入监控页列表。"
];

const defaultRuleTargetGroups: Record<string, string[]> = {
  consecutive_move: ["holding"],
  new_extreme: ["holding"],
  watchlist_new_low: ["all_watchlist"]
};

export function MonitorPage() {
  const [focusItems, setFocusItems] = useState<MonitorFocus[]>([]);
  const [runs, setRuns] = useState<MonitorRun[]>([]);
  const [setting, setSetting] = useState<MonitorSetting | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isScanning, setIsScanning] = useState(false);
  const [isRuleDialogOpen, setIsRuleDialogOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scanResult, setScanResult] = useState<AlertScanResult | null>(null);

  async function loadData() {
    setIsLoading(true);
    setError(null);
    try {
      const [nextFocusItems, nextRuns, nextSetting] = await Promise.all([
        listMonitorFocus(),
        listMonitorRuns(10),
        getMonitorSetting()
      ]);
      setFocusItems(nextFocusItems);
      setRuns(nextRuns);
      setSetting(nextSetting);
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载监控数据失败");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  async function handleScan() {
    setIsScanning(true);
    setError(null);
    try {
      const result = await scanAlerts(true);
      setScanResult(result);
      setFocusItems(result.focus_items);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "运行监控检测失败");
    } finally {
      setIsScanning(false);
    }
  }

  const latestRun = scanResult?.run ?? runs[0] ?? null;

  return (
    <>
      <PageHeader
        title="监控系统"
        eyebrow="持仓成本、连续走势、阶段高低点与重点关注聚合"
        rightSlot={
          <div className="monitor-header-actions">
            <button className="secondary-button" onClick={() => setIsRuleDialogOpen(true)} type="button">
              规则设置
            </button>
            <button className="primary-button" disabled={isScanning} onClick={handleScan} type="button">
              {isScanning ? "扫描中" : "立即扫描"}
            </button>
          </div>
        }
      />

      {error ? <div className="error-text">{error}</div> : null}

      <section className="panel alert-scan-summary">
        <div>
          <strong>重点关注 {latestRun?.focus_count ?? focusItems.length} 只</strong>
          <span>
            股票 {latestRun?.checked_stocks ?? 0} 只，持仓 {latestRun?.checked_holdings ?? 0} 只，
            关注池 {latestRun?.checked_watchlist ?? 0} 只，新增提醒 {latestRun?.created_events ?? 0} 条，
            去重 {latestRun?.skipped_duplicates ?? 0} 条
          </span>
        </div>
        <span className="alert-scan-source">数据源 {latestRun?.source ?? "-"}</span>
      </section>

      <section className="panel">
        <div className="panel-title">
          <h2>重点关注</h2>
          <span>{focusItems.length} 只</span>
        </div>
        <div className="alert-rule-list">
          {focusItems.map((item) => (
            <article className={`alert-rule-card ${item.severity}`} key={item.id}>
              <div>
                <strong>{item.stock?.name ?? "未知股票"}</strong>
                <span>{item.stock?.ts_code ?? "-"} · {severityLabels[item.severity]} · {item.event_count} 条触发</span>
              </div>
              <div>
                <strong>{item.score.toFixed(0)}</strong>
                <span>监控评分</span>
              </div>
              <div>
                {item.reasons.slice(0, 3).map((reason) => (
                  <span key={reason}>{reason}</span>
                ))}
              </div>
            </article>
          ))}
          {focusItems.length === 0 && !isLoading ? <div className="empty-state">暂无重点关注股票</div> : null}
          {isLoading ? <div className="empty-state">加载中</div> : null}
        </div>
      </section>

      <section className="panel">
        <div className="panel-title">
          <h2>扫描记录</h2>
          <span>{runs.length} 次</span>
        </div>
        <div className="stack">
          {runs.map((run) => (
            <article className="alert-row info" key={run.id}>
              <strong>{formatDateTime(run.started_at)} · {run.status}</strong>
              <span>
                新增 {run.created_events} 条，重点关注 {run.focus_count} 只，数据源 {run.source}
              </span>
              <small>股票 {run.checked_stocks} · 持仓 {run.checked_holdings} · 关注池 {run.checked_watchlist}</small>
            </article>
          ))}
          {runs.length === 0 && !isLoading ? <div className="empty-state">暂无扫描记录</div> : null}
        </div>
      </section>

      {isRuleDialogOpen && setting ? (
        <MonitorRulesDialog
          setting={setting}
          onClose={() => setIsRuleDialogOpen(false)}
          onSaved={(nextSetting) => setSetting(nextSetting)}
        />
      ) : null}
    </>
  );
}

type MonitorRulesDialogProps = {
  setting: MonitorSetting;
  onClose: () => void;
  onSaved: (setting: MonitorSetting) => void;
};

function MonitorRulesDialog({ setting, onClose, onSaved }: MonitorRulesDialogProps) {
  const [draft, setDraft] = useState<Record<string, unknown>>(setting.settings);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const enabledRules = getEnabledRules(draft);
  const ruleTargetGroups = getRuleTargetGroups(draft);

  async function toggleRule(ruleKey: string) {
    const nextDraft = {
      ...draft,
      enabled_rules: {
        ...enabledRules,
        [ruleKey]: !enabledRules[ruleKey]
      }
    };
    setDraft(nextDraft);
    setIsSaving(true);
    setError(null);
    try {
      const nextSetting = await updateMonitorSetting({ settings: nextDraft });
      setDraft(nextSetting.settings);
      onSaved(nextSetting);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存规则设置失败");
    } finally {
      setIsSaving(false);
    }
  }

  async function updateTargetGroup(ruleKey: string, groupKey: string) {
    const nextDraft = {
      ...draft,
      rule_target_groups: {
        ...ruleTargetGroups,
        [ruleKey]: [groupKey]
      }
    };
    setDraft(nextDraft);
    setIsSaving(true);
    setError(null);
    try {
      const nextSetting = await updateMonitorSetting({ settings: nextDraft });
      setDraft(nextSetting.settings);
      onSaved(nextSetting);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存适用股票组失败");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog monitor-rules-dialog" role="dialog" aria-modal="true" aria-label="监控规则设置">
        <header className="dialog-header">
          <div>
            <h2>内置规则</h2>
            <span>查看监控规程、参数和说明，关闭后下次扫描不再触发对应规则</span>
          </div>
          <div className="dialog-header-actions">
            <button className="secondary-button" onClick={onClose} type="button">关闭</button>
          </div>
        </header>
        <div className="stock-profile-content monitor-rules-content">
          {error ? <p className="error-text dialog-error">{error}</p> : null}
          <section className="monitor-parameter-panel">
            {globalParameterKeys.map((key) => (
              <div className="monitor-parameter" key={key}>
                <span>{parameterLabels[key] ?? key}</span>
                <strong>{formatSettingValue(key, draft[key])}</strong>
              </div>
            ))}
          </section>
          <section className="monitor-rule-grid">
            {builtinRules.map((rule) => (
              <article className="monitor-rule-card" key={rule.key}>
                <div>
                  <strong>{rule.name}</strong>
                  <span>{rule.scope}</span>
                </div>
                <p>{rule.description}</p>
                <div className="monitor-rule-params">
                  {rule.params.map((param) => (
                    <span key={param}>{parameterLabels[param] ?? param}: {formatSettingValue(param, draft[param])}</span>
                  ))}
                </div>
                {rule.holdingRule ? (
                  <div className="monitor-target-groups fixed">
                    <span>固定适用于持仓股票</span>
                  </div>
                ) : (
                  <div className="monitor-target-groups">
                    <label>
                      <span>适用股票组</span>
                      <select
                        disabled={isSaving}
                        value={(ruleTargetGroups[rule.key] ?? defaultRuleTargetGroups[rule.key] ?? ["all_watchlist"])[0]}
                        onChange={(event) => void updateTargetGroup(rule.key, event.target.value)}
                      >
                        {targetGroups.map((group) => (
                          <option key={group.key} value={group.key}>
                            {group.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                )}
                <label className="monitor-rule-toggle">
                  <input
                    checked={enabledRules[rule.key] ?? true}
                    disabled={isSaving}
                    onChange={() => void toggleRule(rule.key)}
                    type="checkbox"
                  />
                  <span>{enabledRules[rule.key] ?? true ? "启用" : "关闭"}</span>
                </label>
              </article>
            ))}
          </section>
          <section className="monitor-score-guide">
            <div>
              <h3>重点关注评分</h3>
              <span>监控扫描会先生成事件，再按股票聚合成重点关注分数。</span>
            </div>
            <ul>
              {focusScoreFormula.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>
        </div>
      </section>
    </div>
  );
}

function getEnabledRules(settings: Record<string, unknown>) {
  const raw = settings.enabled_rules;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return Object.fromEntries(builtinRules.map((rule) => [rule.key, true])) as Record<string, boolean>;
  }
  return {
    ...Object.fromEntries(builtinRules.map((rule) => [rule.key, true])),
    ...(raw as Record<string, boolean>)
  };
}

function getRuleTargetGroups(settings: Record<string, unknown>) {
  const raw = settings.rule_target_groups;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return defaultRuleTargetGroups;
  }
  return {
    ...defaultRuleTargetGroups,
    ...(raw as Record<string, string[]>)
  };
}

function formatSettingValue(key: string, value: unknown) {
  if (key === "enabled_rules") {
    return "规则开关";
  }
  if (key === "rule_target_groups") {
    return "适用范围";
  }
  if (Array.isArray(value)) {
    return value.map((item) => `${item}日`).join(" / ");
  }
  if (typeof value === "boolean") {
    return value ? "开启" : "关闭";
  }
  if (typeof value === "number") {
    if (key.endsWith("_pct")) {
      return `${value}%`;
    }
    if (key.endsWith("_minutes")) {
      return `${value}分钟`;
    }
    if (key.endsWith("_days")) {
      return `${value}日`;
    }
    return String(value);
  }
  return value == null ? "-" : String(value);
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(new Date(value));
}
