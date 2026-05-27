import { Fragment, useEffect, useState, type FormEvent } from "react";
import { PageHeader } from "../components/PageHeader";
import {
  AlertScanResult,
  getMonitorSetting,
  listMonitorFocus,
  listMonitorRuns,
  listMonitorSnapshots,
  MonitorFocus,
  MonitorRun,
  MonitorScanSnapshot,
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
    description: "当持仓股票相对平均成本下跌或上涨超过阈值时触发，用于识别需要复核的亏损扩大或盈利扩大。",
    score: "下跌分=45+min(跌幅*3,45)；上涨分=35+min(涨幅*2,45)。"
  },
  {
    key: "consecutive_move",
    name: "连续涨跌",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["consecutive_days"],
    description: "当目标股票组中的股票连续上涨或下跌达到设定交易日数量时触发，用于识别短期趋势延续。",
    score: "下跌分=35+min(天数*8,45)；上涨分=25+min(天数*7,40)。"
  },
  {
    key: "new_extreme",
    name: "阶段高低点",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["holding_extreme_windows"],
    description: "当目标股票组中的股票创近一周、两周或四周新高新低时触发，用于识别价格区间突破。",
    score: "事件分=28+min(窗口日数/2,45)，新低额外+8。"
  },
  {
    key: "multi_month_new_low",
    name: "触达多月新低",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["multi_month_new_low_windows"],
    description: "当目标股票组中的股票创近两月、四月或六月新低时触发，用于发现低位机会或关注逻辑失效。",
    score: "事件分=30+min(月数*12,45)+关注级别加分，高+12、中+5、低+0。"
  },
  {
    key: "near_52_week_extreme",
    name: "接近52周高低位",
    scope: "可配置股票组",
    holdingRule: false,
    params: ["near_52_week_extreme_thresholds"],
    description: "当目标股票组中的股票距离52周最高价或最低价进入3%、5%、7%档位时触发，用于识别接近年度高低位的机会和风险。",
    score: "高位分=34+(7-档位)*5+异常加分；低位分=42+(7-档位)*6+严重度加分。"
  }
];

const parameterLabels: Record<string, string> = {
  cooldown_minutes: "冷却时间",
  focus_score_threshold: "重点关注分数线",
  holding_cost_drop_pct: "成本下跌阈值",
  holding_cost_rise_pct: "成本上涨阈值",
  consecutive_days: "连续涨跌天数",
  holding_extreme_windows: "阶段高低点窗口",
  multi_month_new_low_windows: "多月新低月份",
  near_52_week_extreme_thresholds: "52周高低位接近档位",
  history_lookback_days: "历史行情回看",
  ai_summary_enabled: "AI 整合摘要",
  focus_score_multipliers: "关注级别分数因子",
  price_anchor_offsets: "锚点价格区间",
  price_anchor_multipliers: "锚点区间关注因子",
  price_anchor_default_multiplier: "未设置锚点默认因子",
  rule_target_groups: "规则适用股票组"
};

const globalParameterKeys = [
  "cooldown_minutes",
  "history_lookback_days",
  "focus_score_multipliers",
  "price_anchor_offsets",
  "price_anchor_multipliers",
  "price_anchor_default_multiplier",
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
  "接近52周高低位按3%、5%、7%档位提高分数，越接近极值分数越高。",
  "同一股票多条触发会叠加数量加分，每条 8 分，最多 30 分。",
  "出现 Warning 加 6 分，出现 Critical 加 12 分。",
  "聚合后按股票身份乘以关注因子：持仓 1.0，高关注 0.9，中关注 0.7，低关注 0.5。",
  "再按价格锚点区间乘以锚点区间关注因子；未设置锚点或当前价不可用时使用默认因子。",
  "最终分数封顶 100，达到重点关注分数线后进入监控页列表。"
];

const defaultRuleTargetGroups: Record<string, string[]> = {
  consecutive_move: ["holding"],
  new_extreme: ["holding"],
  multi_month_new_low: ["all_watchlist"],
  near_52_week_extreme: ["all_watchlist"]
};

const monitorScheduleItems = [
  "交易日 09:30 开始第一次自动扫描",
  "上午 10:00 / 10:30 / 11:00 / 11:30 继续扫描",
  "下午 13:00 / 13:30 / 14:00 / 14:30 / 15:00 继续扫描",
  "每次执行前会再次确认当前是 A 股交易时间"
];

type MonitorPageProps = {
  onViewStock?: (stockId: number) => void;
};

export function MonitorPage({ onViewStock }: MonitorPageProps) {
  const [focusItems, setFocusItems] = useState<MonitorFocus[]>([]);
  const [runs, setRuns] = useState<MonitorRun[]>([]);
  const [snapshots, setSnapshots] = useState<MonitorScanSnapshot[]>([]);
  const [setting, setSetting] = useState<MonitorSetting | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isScanning, setIsScanning] = useState(false);
  const [isRuleDialogOpen, setIsRuleDialogOpen] = useState(false);
  const [isMonitorSettingsOpen, setIsMonitorSettingsOpen] = useState(false);
  const [selectedSnapshot, setSelectedSnapshot] = useState<MonitorScanSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [scanResult, setScanResult] = useState<AlertScanResult | null>(null);

  async function loadData() {
    setIsLoading(true);
    setError(null);
    try {
      const [nextFocusItems, nextRuns, nextSnapshots, nextSetting] = await Promise.all([
        listMonitorFocus(),
        listMonitorRuns(100),
        listMonitorSnapshots(100),
        getMonitorSetting()
      ]);
      setFocusItems(nextFocusItems);
      setRuns(nextRuns);
      setSnapshots(nextSnapshots);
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
  const focusOnlyItems = focusItems.filter((item) => item.is_focus);
  const secondaryScanItems = focusItems.filter((item) => !item.is_focus);
  const snapshotsByRunId = new Map<number, MonitorScanSnapshot>(
    snapshots
      .filter((snapshot): snapshot is MonitorScanSnapshot & { run_id: number } => typeof snapshot.run_id === "number")
      .map((snapshot) => [snapshot.run_id, snapshot])
  );
  const displayRuns = getDisplayMonitorRuns(runs);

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
            <button className="secondary-button" onClick={() => setIsMonitorSettingsOpen(true)} type="button">
              监控设置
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
          <strong>重点关注 {latestRun?.focus_count ?? focusOnlyItems.length} 只</strong>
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
          <span>{focusOnlyItems.length} 只</span>
        </div>
        <div className="alert-rule-list">
          {focusOnlyItems.map((item) => (
            <MonitorResultCard item={item} key={item.id} onViewStock={onViewStock} />
          ))}
          {focusOnlyItems.length === 0 && !isLoading ? <div className="empty-state">暂无重点关注股票</div> : null}
          {isLoading ? <div className="empty-state">加载中</div> : null}
        </div>
      </section>

      <section className="panel">
        <details className="monitor-secondary-results">
          <summary>
            <div>
              <h2>未入重点关注</h2>
              <span>低于关注分数线的扫描结果</span>
            </div>
            <strong>{secondaryScanItems.length} 只</strong>
          </summary>
          <div className="alert-rule-list">
            {secondaryScanItems.map((item) => (
              <MonitorResultCard item={item} key={item.id} onViewStock={onViewStock} />
            ))}
            {secondaryScanItems.length === 0 && !isLoading ? <div className="empty-state">暂无低分扫描结果</div> : null}
            {isLoading ? <div className="empty-state">加载中</div> : null}
          </div>
        </details>
      </section>

      <section className="panel">
        <div className="panel-title">
          <h2>扫描记录</h2>
          <span>{displayRuns.length} 次</span>
        </div>
        <div className="stack">
          {displayRuns.map((run) => {
            const snapshot = snapshotsByRunId.get(run.id);
            return (
              <article className="alert-row info monitor-run-row" key={run.id}>
                <div>
                  <strong>{formatDateTime(run.started_at)} · {run.status}</strong>
                  <span>
                    新增 {run.created_events} 条，重点关注 {run.focus_count} 只，数据源 {run.source}
                  </span>
                  <small>股票 {run.checked_stocks} · 持仓 {run.checked_holdings} · 关注池 {run.checked_watchlist}</small>
                </div>
                <button
                  className="secondary-button monitor-run-view-button"
                  disabled={!snapshot}
                  onClick={() => snapshot && setSelectedSnapshot(snapshot)}
                  type="button"
                >
                  查看
                </button>
              </article>
            );
          })}
          {displayRuns.length === 0 && !isLoading ? <div className="empty-state">暂无扫描记录</div> : null}
        </div>
      </section>

      {isRuleDialogOpen && setting ? (
        <MonitorRulesDialog
          setting={setting}
          onClose={() => setIsRuleDialogOpen(false)}
          onSaved={(nextSetting) => setSetting(nextSetting)}
        />
      ) : null}

      {isMonitorSettingsOpen && setting ? (
        <MonitorSettingsDialog
          latestRun={latestRun}
          setting={setting}
          onClose={() => setIsMonitorSettingsOpen(false)}
        />
      ) : null}

      {selectedSnapshot ? (
        <MonitorSnapshotDialog snapshot={selectedSnapshot} onClose={() => setSelectedSnapshot(null)} />
      ) : null}
    </>
  );
}

type MonitorResultCardProps = {
  item: MonitorFocus;
  onViewStock?: (stockId: number) => void;
};

type MonitorSnapshotDialogProps = {
  snapshot: MonitorScanSnapshot;
  onClose: () => void;
};

function MonitorSnapshotDialog({ snapshot, onClose }: MonitorSnapshotDialogProps) {
  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog monitor-snapshot-dialog" role="dialog" aria-modal="true" aria-label="扫描记录详情">
        <header className="dialog-header">
          <div>
            <h2>扫描记录</h2>
            <span>{formatDateTime(snapshot.scan_time)} · 运行 #{snapshot.run_id ?? "-"}</span>
          </div>
          <div className="dialog-header-actions">
            <button className="secondary-button" onClick={onClose} type="button">关闭</button>
          </div>
        </header>
        <div className="stock-profile-content monitor-snapshot-content">
          <pre className="monitor-snapshot-text">{snapshot.summary_text || "该扫描记录暂无文本内容。"}</pre>
        </div>
      </section>
    </div>
  );
}

function MonitorResultCard({ item, onViewStock }: MonitorResultCardProps) {
  const [isScoreDialogOpen, setIsScoreDialogOpen] = useState(false);
  const ruleEvents = getMonitorRuleEvents(item);
  return (
    <>
      <article className={`monitor-result-card ${item.severity}`}>
        <button
          className="monitor-result-basic"
          disabled={!item.stock?.id}
          onClick={() => item.stock?.id && onViewStock?.(item.stock.id)}
          title="查看个股页面"
          type="button"
        >
          <div>
            <strong>{item.stock?.name ?? "未知股票"}</strong>
            <span>{item.stock?.ts_code ?? "-"}</span>
          </div>
          <span>{severityLabels[item.severity]} · {item.event_count} 条触发</span>
        </button>
        <button
          aria-label={`查看 ${item.stock?.name ?? "该股票"} 监控评分计算过程`}
          className="monitor-result-score"
          onClick={() => setIsScoreDialogOpen(true)}
          type="button"
        >
          <strong>{item.score.toFixed(0)}</strong>
          <span>监控评分</span>
        </button>
        <div className="monitor-result-rules">
          {ruleEvents.map((event, index) => (
            <div className="monitor-result-rule" key={`${event.message}-${index}`}>
              <div>
                <strong>{formatMonitorType(event.monitor_type) || item.reasons[index] || "监控规则"}</strong>
                {typeof event.score === "number" ? <small>{event.score.toFixed(0)} 分</small> : null}
              </div>
              <span>{stripStockName(event.message, item.stock?.name)}</span>
            </div>
          ))}
        </div>
      </article>
      {isScoreDialogOpen ? (
        <MonitorScoreDialog item={item} onClose={() => setIsScoreDialogOpen(false)} />
      ) : null}
    </>
  );
}

type MonitorScoreDialogProps = {
  item: MonitorFocus;
  onClose: () => void;
};

function MonitorScoreDialog({ item, onClose }: MonitorScoreDialogProps) {
  const scoreBreakdown = getMonitorScoreBreakdown(item);
  const multiplier = getMonitorScoreMultiplier(item);
  const priceAnchorMultiplier = getPriceAnchorMultiplier(item);
  const events = getMonitorRuleEvents(item);
  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog monitor-score-dialog" role="dialog" aria-modal="true" aria-label="监控评分计算过程">
        <header className="dialog-header">
          <div>
            <h2>监控评分</h2>
            <span>{item.stock?.name ?? "未知股票"} · {item.stock?.ts_code ?? "-"}</span>
          </div>
          <div className="dialog-header-actions">
            <button className="secondary-button" onClick={onClose} type="button">关闭</button>
          </div>
        </header>
        <div className="stock-profile-content monitor-score-content">
          <section className="monitor-score-summary">
            <div>
              <span>最终分</span>
              <strong>{item.score.toFixed(2)}</strong>
            </div>
            <div>
              <span>原始聚合分</span>
              <strong>{formatScoreNumber(scoreBreakdown?.rawScore)}</strong>
            </div>
            <div>
              <span>关注因子</span>
              <strong>{multiplier ? `${multiplier.label} x ${multiplier.multiplier.toFixed(2)}` : "-"}</strong>
            </div>
            <div>
              <span>锚点因子</span>
              <strong>
                {priceAnchorMultiplier
                  ? `${priceAnchorMultiplier.label} x ${priceAnchorMultiplier.multiplier.toFixed(2)}`
                  : "-"}
              </strong>
            </div>
            <div>
              <span>重点关注线</span>
              <strong>{formatScoreNumber(scoreBreakdown?.threshold)}</strong>
            </div>
          </section>
          {scoreBreakdown ? (
            <section className="monitor-score-section">
              <h3>聚合计算</h3>
              <div className="monitor-score-breakdown">
                <span>最高事件分</span>
                <strong>{formatScoreNumber(scoreBreakdown.maxEventScore)}</strong>
                <span>触发数量加分</span>
                <strong>{formatScoreNumber(scoreBreakdown.eventCountBonus)}</strong>
                <span>Warning 加分</span>
                <strong>{formatScoreNumber(scoreBreakdown.warningBonus)}</strong>
                <span>Critical 加分</span>
                <strong>{formatScoreNumber(scoreBreakdown.criticalBonus)}</strong>
                <span>原始分</span>
                <strong>{formatScoreNumber(scoreBreakdown.rawScore)}</strong>
                <span>乘以关注因子</span>
                <strong>{formatScoreNumber(scoreBreakdown.attentionAdjustedScore)}</strong>
                <span>乘以锚点因子</span>
                <strong>{formatScoreNumber(scoreBreakdown.adjustedScore)}</strong>
                {priceAnchorMultiplier ? (
                  <>
                    <span>价格锚点</span>
                    <strong>{formatScoreNumber(priceAnchorMultiplier.priceAnchor)}</strong>
                    <span>当前价格</span>
                    <strong>{formatScoreNumber(priceAnchorMultiplier.currentPrice)}</strong>
                  </>
                ) : null}
              </div>
            </section>
          ) : null}
          <section className="monitor-score-section">
            <h3>事件来源</h3>
            <div className="monitor-score-event-list">
              {events.map((event, index) => (
                <article className="monitor-score-event" key={`${event.message}-${index}`}>
                  <div>
                    <strong>{formatMonitorType(event.monitor_type) || item.reasons[index] || "监控规则"}</strong>
                    <span>{formatScoreNumber(event.score)} 分</span>
                  </div>
                  <p>{stripStockName(event.message, item.stock?.name)}</p>
                  {event.score_breakdown ? (
                    <div className="monitor-score-components">
                      <span>基础分</span>
                      <strong>{formatScoreNumber(event.score_breakdown.base)}</strong>
                      {event.score_breakdown.components.map((component) => (
                        <Fragment key={component.key}>
                          <span>{component.label}</span>
                          <strong>{formatScoreNumber(component.value)}</strong>
                        </Fragment>
                      ))}
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          </section>
        </div>
      </section>
    </div>
  );
}

type MonitorRulesDialogProps = {
  setting: MonitorSetting;
  onClose: () => void;
  onSaved: (setting: MonitorSetting) => void;
};

function MonitorRulesDialog({ setting, onClose, onSaved }: MonitorRulesDialogProps) {
  const [draft, setDraft] = useState<Record<string, unknown>>(setting.settings);
  const [focusThresholdInput, setFocusThresholdInput] = useState(String(getSettingNumber(setting.settings, "focus_score_threshold") ?? 55));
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

  async function updateFocusScoreThreshold(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextThreshold = Number(focusThresholdInput);
    if (!Number.isFinite(nextThreshold) || nextThreshold < 0 || nextThreshold > 100) {
      setError("重点关注分数线需要在 0 到 100 之间");
      return;
    }
    const nextDraft = {
      ...draft,
      focus_score_threshold: Math.round(nextThreshold * 100) / 100
    };
    setDraft(nextDraft);
    setIsSaving(true);
    setError(null);
    try {
      const nextSetting = await updateMonitorSetting({ settings: nextDraft });
      setDraft(nextSetting.settings);
      setFocusThresholdInput(String(getSettingNumber(nextSetting.settings, "focus_score_threshold") ?? nextThreshold));
      onSaved(nextSetting);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存重点关注分数线失败");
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
            <form className="monitor-threshold-editor" onSubmit={(event) => void updateFocusScoreThreshold(event)}>
              <span>{parameterLabels.focus_score_threshold}</span>
              <input
                aria-label="重点关注分数线"
                disabled={isSaving}
                max="100"
                min="0"
                onChange={(event) => setFocusThresholdInput(event.target.value)}
                step="1"
                type="number"
                value={focusThresholdInput}
              />
              <button className="primary-button" disabled={isSaving} type="submit">保存</button>
            </form>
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
                  <strong>{rule.name}</strong><br/>
                  <span>{rule.scope}</span>
                </div>
                <div className="monitor-rule-description">
                  <p>{rule.description}</p>
                  <p className="monitor-rule-score">{rule.score}</p>
                </div>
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

type MonitorSettingsDialogProps = {
  setting: MonitorSetting;
  latestRun: MonitorRun | null;
  onClose: () => void;
};

function MonitorSettingsDialog({ setting, latestRun, onClose }: MonitorSettingsDialogProps) {
  const cooldownMinutes = getSettingNumber(setting.settings, "cooldown_minutes");
  const focusScoreThreshold = getSettingNumber(setting.settings, "focus_score_threshold");
  const historyLookbackDays = getSettingNumber(setting.settings, "history_lookback_days");

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog monitor-settings-dialog" role="dialog" aria-modal="true" aria-label="自动监控设置">
        <header className="dialog-header">
          <div>
            <h2>监控设置</h2>
            <span>自动扫描计划、运行保护和通知去重设置</span>
          </div>
          <div className="dialog-header-actions">
            <button className="secondary-button" onClick={onClose} type="button">关闭</button>
          </div>
        </header>
        <div className="stock-profile-content monitor-settings-content">
          <section className="monitor-setting-section">
            <div className="monitor-setting-section-title">
              <h3>自动扫描</h3>
              <span>{setting.enabled ? "已启用" : "已停用"}</span>
            </div>
            <div className="monitor-schedule-list">
              {monitorScheduleItems.map((item) => (
                <div key={item}>{item}</div>
              ))}
            </div>
          </section>

          <section className="monitor-setting-grid">
            <div className="monitor-setting-card">
              <span>交易日保护</span>
              <strong>A 股交易日历</strong>
              <p>自动任务触发后会先检查交易日和交易时段；午休、周末、休市日或无法确认交易状态时不会扫描。</p>
            </div>
            <div className="monitor-setting-card">
              <span>通知方式</span>
              <strong>重点关注 Bark 推送</strong>
              <p>自动扫描与立即扫描共用同一套监控引擎；提醒记录会完整保留，只有达到重点关注分数线的股票会同步发送 Bark 通知。</p>
            </div>
            <div className="monitor-setting-card">
              <span>冷却去重</span>
              <strong>{cooldownMinutes == null ? "-" : `${cooldownMinutes} 分钟`}</strong>
              <p>同一用户、同一股票、同一触发条件在冷却时间内重复命中时，不再新增提醒记录。</p>
            </div>
            <div className="monitor-setting-card">
              <span>重点关注分数线</span>
              <strong>{focusScoreThreshold == null ? "-" : `${focusScoreThreshold} 分`}</strong>
              <p>扫描会按股票聚合触发原因，达到分数线后进入监控页面的重点关注列表。</p>
            </div>
            <div className="monitor-setting-card">
              <span>历史行情回看</span>
              <strong>{historyLookbackDays == null ? "-" : `${historyLookbackDays} 日`}</strong>
              <p>阶段高低点、连续涨跌等规则会用这段历史行情构建监控特征。</p>
            </div>
            <div className="monitor-setting-card">
              <span>最近扫描</span>
              <strong>{latestRun ? formatDateTime(latestRun.started_at) : "-"}</strong>
              <p>{latestRun ? `状态 ${latestRun.status}，新增 ${latestRun.created_events} 条，去重 ${latestRun.skipped_duplicates} 条。` : "暂无扫描记录。"}</p>
            </div>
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

function getSettingNumber(settings: Record<string, unknown>, key: string) {
  const value = settings[key];
  return typeof value === "number" ? value : null;
}

type MonitorRuleEvent = {
  monitor_type?: string;
  message: string;
  score?: number;
  score_breakdown?: MonitorEventScoreBreakdown;
};

type MonitorScoreComponent = {
  key: string;
  label: string;
  value: number;
};

type MonitorEventScoreBreakdown = {
  base?: number;
  components: MonitorScoreComponent[];
};

type MonitorFocusScoreBreakdown = {
  maxEventScore?: number;
  eventCountBonus?: number;
  criticalBonus?: number;
  warningBonus?: number;
  rawScore?: number;
  attentionMultiplier?: number;
  priceAnchorMultiplier?: number;
  attentionAdjustedScore?: number;
  adjustedScore?: number;
  threshold?: number;
};

function getMonitorRuleEvents(item: MonitorFocus): MonitorRuleEvent[] {
  const rawEvents = item.raw_context.events;
  if (Array.isArray(rawEvents) && rawEvents.length > 0) {
    const events: MonitorRuleEvent[] = [];
    rawEvents.forEach((event) => {
      if (!event || typeof event !== "object" || Array.isArray(event)) {
        return;
      }
      const record = event as Record<string, unknown>;
      const message = typeof record.message === "string" ? record.message : "";
      if (!message) {
        return;
      }
      events.push({
        monitor_type: typeof record.monitor_type === "string" ? record.monitor_type : undefined,
        message,
        score: typeof record.score === "number" ? record.score : undefined,
        score_breakdown: parseMonitorEventScoreBreakdown(record.score_breakdown)
      });
    });
    return events.slice(0, 6);
  }
  return item.reasons.slice(0, 6).map((reason) => ({ message: reason }));
}

function formatMonitorType(value: string | undefined) {
  if (!value) {
    return "";
  }
  return builtinRules.find((rule) => rule.key === value)?.name ?? value;
}

function getMonitorScoreMultiplier(item: MonitorFocus) {
  const raw = item.raw_context.score_multiplier;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null;
  }
  const record = raw as Record<string, unknown>;
  if (typeof record.multiplier !== "number") {
    return null;
  }
  return {
    label: typeof record.label === "string" ? record.label : "关注因子",
    multiplier: record.multiplier
  };
}

function getPriceAnchorMultiplier(item: MonitorFocus) {
  const raw = item.raw_context.price_anchor_multiplier;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null;
  }
  const record = raw as Record<string, unknown>;
  if (typeof record.multiplier !== "number") {
    return null;
  }
  return {
    label: typeof record.label === "string" ? record.label : "锚点因子",
    multiplier: record.multiplier,
    priceAnchor: toOptionalNumber(record.price_anchor),
    currentPrice: toOptionalNumber(record.current_price)
  };
}

function getMonitorScoreBreakdown(item: MonitorFocus): MonitorFocusScoreBreakdown | null {
  const raw = item.raw_context.score_breakdown;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null;
  }
  const record = raw as Record<string, unknown>;
  const rawScore = toOptionalNumber(record.raw_score);
  const attentionMultiplier = toOptionalNumber(record.attention_multiplier);
  return {
    maxEventScore: toOptionalNumber(record.max_event_score),
    eventCountBonus: toOptionalNumber(record.event_count_bonus),
    criticalBonus: toOptionalNumber(record.critical_bonus),
    warningBonus: toOptionalNumber(record.warning_bonus),
    rawScore,
    attentionMultiplier,
    priceAnchorMultiplier: toOptionalNumber(record.price_anchor_multiplier),
    attentionAdjustedScore:
      rawScore !== undefined && attentionMultiplier !== undefined ? rawScore * attentionMultiplier : undefined,
    adjustedScore: toOptionalNumber(record.adjusted_score),
    threshold: toOptionalNumber(item.raw_context.focus_score_threshold)
  };
}

function parseMonitorEventScoreBreakdown(value: unknown): MonitorEventScoreBreakdown | undefined {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }
  const record = value as Record<string, unknown>;
  const rawComponents = record.components;
  const components = Array.isArray(rawComponents)
    ? rawComponents.flatMap((component): MonitorScoreComponent[] => {
        if (!component || typeof component !== "object" || Array.isArray(component)) {
          return [];
        }
        const componentRecord = component as Record<string, unknown>;
        const componentValue = toOptionalNumber(componentRecord.value);
        if (componentValue == null) {
          return [];
        }
        return [
          {
            key: typeof componentRecord.key === "string" ? componentRecord.key : String(componentRecord.label ?? componentValue),
            label: typeof componentRecord.label === "string" ? componentRecord.label : "加分项",
            value: componentValue
          }
        ];
      })
    : [];
  return {
    base: toOptionalNumber(record.base),
    components
  };
}

function toOptionalNumber(value: unknown) {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function formatScoreNumber(value: number | undefined) {
  return typeof value === "number" ? value.toFixed(Number.isInteger(value) ? 0 : 2) : "-";
}

function stripStockName(message: string, stockName: string | undefined) {
  if (!stockName) {
    return message;
  }
  return message.replace(new RegExp(`^${escapeRegExp(stockName)}[：:，,\\s-]*`), "");
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function formatSettingValue(key: string, value: unknown) {
  if (key === "enabled_rules") {
    return "规则开关";
  }
  if (key === "rule_target_groups") {
    return "适用范围";
  }
  if (key === "focus_score_multipliers" && value && typeof value === "object" && !Array.isArray(value)) {
    const record = value as Record<string, unknown>;
    return [
      ["holding", "持仓"],
      ["high", "高"],
      ["medium", "中"],
      ["low", "低"]
    ]
      .map(([factorKey, label]) => `${label} ${typeof record[factorKey] === "number" ? record[factorKey] : "-"}`)
      .join(" / ");
  }
  if (key === "price_anchor_offsets" && Array.isArray(value)) {
    return value.map((item) => `${Number(item) >= 0 ? "+" : ""}${item}`).join(" / ");
  }
  if (key === "price_anchor_multipliers" && Array.isArray(value)) {
    return value.map((item) => `${item}x`).join(" / ");
  }
  if (Array.isArray(value)) {
    const unit = key === "multi_month_new_low_windows" ? "个月" : key === "near_52_week_extreme_thresholds" ? "%" : "日";
    return value.map((item) => `${item}${unit}`).join(" / ");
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
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(parseBackendDate(value));
}

function getDisplayMonitorRuns(runs: MonitorRun[]) {
  const todayKey = formatDateKey(new Date());
  const seenPastDates = new Set<string>();
  const displayRuns: MonitorRun[] = [];
  for (const run of runs) {
    const runDateKey = formatDateKey(parseBackendDate(run.started_at));
    if (runDateKey === todayKey) {
      displayRuns.push(run);
      continue;
    }
    if (seenPastDates.has(runDateKey)) {
      continue;
    }
    seenPastDates.add(runDateKey);
    displayRuns.push(run);
  }
  return displayRuns;
}

function formatDateKey(value: Date) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit"
  }).formatToParts(value);
  const year = parts.find((part) => part.type === "year")?.value ?? "0000";
  const month = parts.find((part) => part.type === "month")?.value ?? "00";
  const day = parts.find((part) => part.type === "day")?.value ?? "00";
  return `${year}-${month}-${day}`;
}

function parseBackendDate(value: string) {
  const hasTimezone = /(?:z|[+-]\d{2}:?\d{2})$/i.test(value);
  return new Date(hasTimezone ? value : `${value}Z`);
}
