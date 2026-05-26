import { Plus, Trash2, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  createStockTrade,
  deleteStockTrade,
  getStockProfile,
  getStockSnapshot,
  updateStockProfile,
  type Stock,
  type StockProfile,
  type StockProfileUpdate,
  type TradeRecordCreate
} from "../services/api";

type StockProfileDialogProps = {
  stock: Stock | null;
  onClose: () => void;
  initialSection?: "holding";
};

type ProfileForm = {
  attention_level: StockProfileUpdate["attention_level"];
  focus_type: string;
  price_anchor: string;
  reason: string;
  tags: string;
  note: string;
  analysis_report: string;
  quantity: string;
  average_cost: string;
  broker: string;
  trade_strategy: string;
  position_note: string;
};

type TradeForm = {
  trade_type: TradeRecordCreate["trade_type"];
  trade_date: string;
  price: string;
  quantity: string;
  reason: string;
  note: string;
};

const emptyProfileForm: ProfileForm = {
  attention_level: "medium",
  focus_type: "",
  price_anchor: "",
  reason: "",
  tags: "",
  note: "",
  analysis_report: "",
  quantity: "0",
  average_cost: "0",
  broker: "",
  trade_strategy: "",
  position_note: ""
};

function createEmptyTradeForm(): TradeForm {
  return {
    trade_type: "buy",
    trade_date: new Date().toISOString().slice(0, 10),
    price: "",
    quantity: "",
    reason: "",
    note: ""
  };
}

function formatMoney(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return value.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
}

function formatPercent(value?: number | null) {
  if (value === null || value === undefined) {
    return "-";
  }
  return `${value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })}%`;
}

function formatDateTime(value?: string | null) {
  if (!value) {
    return "-";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  });
}

function formatFullDateTime(value?: string | null) {
  if (!value) {
    return "暂无";
  }
  const date = new Date(value.replace(" ", "T"));
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  const pad = (numberValue: number) => String(numberValue).padStart(2, "0");
  return `${date.getFullYear()}/${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

function profileToForm(profile: StockProfile): ProfileForm {
  return {
    attention_level: profile.watchlist.attention_level,
    focus_type: profile.watchlist.focus_type ?? "",
    price_anchor: profile.watchlist.price_anchor ? String(profile.watchlist.price_anchor) : "",
    reason: profile.watchlist.reason ?? "",
    tags: profile.watchlist.tags.join("，"),
    note: profile.watchlist.note ?? "",
    analysis_report: profile.watchlist.analysis_report ?? "",
    quantity: String(profile.holding.quantity ?? 0),
    average_cost: String(profile.holding.average_cost ?? 0),
    broker: profile.holding.broker ?? "",
    trade_strategy: profile.holding.trade_strategy ?? "",
    position_note: profile.holding.position_note ?? ""
  };
}

function parseNumber(value: string) {
  const numericValue = Number(value);
  return Number.isFinite(numericValue) ? numericValue : 0;
}

function parseOptionalPositiveNumber(value: string) {
  const numericValue = Number(value);
  return Number.isFinite(numericValue) && numericValue > 0 ? numericValue : null;
}

function splitTags(value: string) {
  return value
    .split(/[,\uFF0C]/)
    .map((tag) => tag.trim())
    .filter(Boolean);
}

const attentionOptions: Array<{ label: string; value: ProfileForm["attention_level"] }> = [
  { label: "低", value: "low" },
  { label: "中", value: "medium" },
  { label: "高", value: "high" }
];

const brokerOptions = ["广发证券", "中信证券", "招商证券", "华泰证券"];

const tradeStrategyOptions = ["网格交易", "定价买入", "定价卖出", "批量买入", "批量卖出", "条件买入", "条件卖出"];

const tradeTypeOptions: Array<{ label: string; value: TradeForm["trade_type"] }> = [
  { label: "买入", value: "buy" },
  { label: "卖出", value: "sell" }
];

export function StockProfileDialog({ stock, onClose, initialSection }: StockProfileDialogProps) {
  const [profile, setProfile] = useState<StockProfile | null>(null);
  const [profileForm, setProfileForm] = useState<ProfileForm>(emptyProfileForm);
  const [savedProfileForm, setSavedProfileForm] = useState<ProfileForm>(emptyProfileForm);
  const [tradeForm, setTradeForm] = useState<TradeForm>(() => createEmptyTradeForm());
  const [currentPrice, setCurrentPrice] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isAddingTrade, setIsAddingTrade] = useState(false);
  const [deletingTradeId, setDeletingTradeId] = useState<number | null>(null);
  const contentRef = useRef<HTMLDivElement | null>(null);
  const holdingSectionRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!stock?.id) {
      return;
    }
    let isCancelled = false;
    setIsLoading(true);
    setError(null);
    setProfile(null);
    void getStockProfile(stock.id)
      .then((nextProfile) => {
        if (!isCancelled) {
          setProfile(nextProfile);
          const nextForm = profileToForm(nextProfile);
          setProfileForm(nextForm);
          setSavedProfileForm(nextForm);
        }
      })
      .catch((err) => {
        if (!isCancelled) {
          setError(err instanceof Error ? err.message : "无法加载股票信息");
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
  }, [stock?.id]);

  useEffect(() => {
    if (!stock?.id || isLoading || !profile) {
      return;
    }
    const frameId = window.requestAnimationFrame(() => {
      if (initialSection === "holding") {
        holdingSectionRef.current?.scrollIntoView({ block: "start" });
      } else {
        contentRef.current?.scrollTo({ top: 0 });
      }
    });
    return () => window.cancelAnimationFrame(frameId);
  }, [initialSection, isLoading, profile, stock?.id]);

  useEffect(() => {
    if (!stock?.id) {
      return;
    }
    let isCancelled = false;
    setCurrentPrice(null);
    void getStockSnapshot(stock.id)
      .then((snapshot) => {
        if (!isCancelled) {
          setCurrentPrice(snapshot.quote.price ?? null);
        }
      })
      .catch(() => {
        if (!isCancelled) {
          setCurrentPrice(null);
        }
      });
    return () => {
      isCancelled = true;
    };
  }, [stock?.id]);

  const priceForHolding = currentPrice;

  const holdingStats = useMemo(() => {
    const quantity = parseNumber(profileForm.quantity);
    const averageCost = parseNumber(profileForm.average_cost);
    const holdingAmount = quantity * averageCost;
    const profitLoss = priceForHolding === null ? null : (priceForHolding - averageCost) * quantity;
    const profitLossPct =
      priceForHolding === null || averageCost <= 0 ? null : ((priceForHolding - averageCost) / averageCost) * 100;
    return { holdingAmount, profitLoss, profitLossPct };
  }, [priceForHolding, profileForm.average_cost, profileForm.quantity]);

  const holdingTone = useMemo(() => {
    const value = holdingStats.profitLoss ?? 0;
    if (value === 0) {
      return undefined;
    }
    return value > 0 ? "up" : "down";
  }, [holdingStats.profitLoss]);

  const tradeAmount = useMemo(() => {
    return parseNumber(tradeForm.price) * parseNumber(tradeForm.quantity);
  }, [tradeForm.price, tradeForm.quantity]);

  const hasProfileChanges = useMemo(() => {
    return JSON.stringify(profileForm) !== JSON.stringify(savedProfileForm);
  }, [profileForm, savedProfileForm]);

  if (!stock) {
    return null;
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!stock?.id) {
      return;
    }
    setIsSaving(true);
    setError(null);
    try {
      const nextProfile = await updateStockProfile(stock.id, {
        attention_level: profileForm.attention_level,
        focus_type: profileForm.focus_type,
        price_anchor: parseOptionalPositiveNumber(profileForm.price_anchor),
        reason: profileForm.reason,
        tags: splitTags(profileForm.tags),
        note: profileForm.note,
        analysis_report: profileForm.analysis_report,
        holding: {
          quantity: parseNumber(profileForm.quantity),
          average_cost: parseNumber(profileForm.average_cost),
          broker: profileForm.broker,
          trade_strategy: profileForm.trade_strategy,
          position_note: profileForm.position_note
        }
      });
      setProfile(nextProfile);
      const nextForm = profileToForm(nextProfile);
      setProfileForm(nextForm);
      setSavedProfileForm(nextForm);
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存股票信息失败");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleAddTrade(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!stock?.id) {
      return;
    }
    setIsAddingTrade(true);
    setError(null);
    try {
      await createStockTrade(stock.id, {
        trade_type: tradeForm.trade_type,
        trade_date: tradeForm.trade_date,
        price: parseNumber(tradeForm.price),
        quantity: parseNumber(tradeForm.quantity),
        fee: 0,
        reason: tradeForm.reason,
        note: tradeForm.note
      });
      const nextProfile = await getStockProfile(stock.id);
      setProfile(nextProfile);
      setTradeForm(createEmptyTradeForm());
    } catch (err) {
      setError(err instanceof Error ? err.message : "新增交易记录失败");
    } finally {
      setIsAddingTrade(false);
    }
  }

  async function handleDeleteTrade(tradeId: number) {
    if (!stock?.id) {
      return;
    }
    setDeletingTradeId(tradeId);
    setError(null);
    try {
      await deleteStockTrade(stock.id, tradeId);
      const nextProfile = await getStockProfile(stock.id);
      setProfile(nextProfile);
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除交易记录失败");
    } finally {
      setDeletingTradeId(null);
    }
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <section className="stock-profile-dialog" role="dialog" aria-modal="true" aria-label={`${stock.name} 股票信息`}>
        <header className="dialog-header">
          <div>
            <h2>{stock.name}</h2>
            <span>{stock.ts_code} · {stock.industry || "-"} · {stock.area || "-"}</span>
          </div>
          <div className="dialog-header-actions">
            <button
              className="primary-button dialog-save-button"
              disabled={isSaving || isLoading || !hasProfileChanges}
              form="stock-profile-form"
              type="submit"
            >
              {isSaving ? "保存中" : "保存信息"}
            </button>
            <button className="icon-button" onClick={onClose} title="关闭" type="button">
              <X size={18} />
            </button>
          </div>
        </header>

        {isLoading ? <div className="empty-state">加载中</div> : null}
        {error ? <p className="error-text dialog-error">{error}</p> : null}

        <div className="stock-profile-content" ref={contentRef}>
          <form className="profile-form" id="stock-profile-form" noValidate onSubmit={handleSave}>
            <section className="profile-section">
              <div className="panel-title">
                <h2>关注信息</h2>
                <span>标签、原因、备注与分析报告</span>
              </div>
              <div className="watchlist-profile-grid">
                <fieldset className="attention-field">
                  <legend>关注级别</legend>
                  <div className="attention-options">
                    {attentionOptions.map((option) => (
                      <label className="attention-choice" key={option.value}>
                        <input
                          checked={profileForm.attention_level === option.value}
                          name="attention-level"
                          onChange={() =>
                            setProfileForm((current) => ({
                              ...current,
                              attention_level: option.value
                            }))
                          }
                          type="radio"
                          value={option.value}
                        />
                        {option.label}
                      </label>
                    ))}
                  </div>
                </fieldset>
                <label className="price-anchor-field">
                  价格锚点
                  <input
                    min="0"
                    placeholder="合理价位"
                    step="0.01"
                    type="number"
                    value={profileForm.price_anchor}
                    onChange={(event) => setProfileForm((current) => ({ ...current, price_anchor: event.target.value }))}
                  />
                </label>
                <label className="focus-type-field">
                  关注类型
                  <input
                    list="focus-type-options"
                    placeholder="价值投资 / 短期关注"
                    value={profileForm.focus_type}
                    onChange={(event) => setProfileForm((current) => ({ ...current, focus_type: event.target.value }))}
                  />
                  <datalist id="focus-type-options">
                    <option value="价值投资" />
                    <option value="短期关注" />
                    <option value="下跌建仓" />
                    <option value="等候清仓" />
                    <option value="观察验证" />
                  </datalist>
                </label>
                <label>
                  标签
                  <input
                    placeholder="低估，分红，回调"
                    value={profileForm.tags}
                    onChange={(event) => setProfileForm((current) => ({ ...current, tags: event.target.value }))}
                  />
                </label>
              </div>
              <label>
                关注原因
                <textarea
                  rows={3}
                  value={profileForm.reason}
                  onChange={(event) => setProfileForm((current) => ({ ...current, reason: event.target.value }))}
                />
              </label>
              <label>
                备注信息
                <textarea
                  rows={3}
                  value={profileForm.note}
                  onChange={(event) => setProfileForm((current) => ({ ...current, note: event.target.value }))}
                />
              </label>
              <label>
                分析报告
                <textarea
                  rows={8}
                  value={profileForm.analysis_report}
                  onChange={(event) =>
                    setProfileForm((current) => ({ ...current, analysis_report: event.target.value }))
                  }
                />
              </label>
            </section>

            <section className="profile-section" ref={holdingSectionRef}>
              <div className="panel-title">
                <h2>
                  持仓情况
                  <small>（更新时间：{formatFullDateTime(profile?.holding.updated_at)}）</small>
                </h2>
                <span className="holding-summary">
                  持仓金额 {formatMoney(holdingStats.holdingAmount)}
                  <span className={holdingTone}>
                    浮动盈亏 {formatMoney(holdingStats.profitLoss)}（{formatPercent(holdingStats.profitLossPct)}）
                  </span>
                </span>
              </div>
              <div className="profile-grid holding-grid">
                <label>
                  持仓数量
                  <input
                    min="0"
                    step="1"
                    type="number"
                    value={profileForm.quantity}
                    onFocus={(event) => event.target.select()}
                    onMouseUp={(event) => event.preventDefault()}
                    onChange={(event) => setProfileForm((current) => ({ ...current, quantity: event.target.value }))}
                  />
                </label>
                <label>
                  平均成本
                  <input
                    min="0"
                    step="0.001"
                    type="number"
                    value={profileForm.average_cost}
                    onFocus={(event) => event.target.select()}
                    onMouseUp={(event) => event.preventDefault()}
                    onChange={(event) =>
                      setProfileForm((current) => ({ ...current, average_cost: event.target.value }))
                    }
                  />
                </label>
                <label>
                  所在券商
                  <select
                    value={profileForm.broker}
                    onChange={(event) => setProfileForm((current) => ({ ...current, broker: event.target.value }))}
                  >
                    <option value="">未选择</option>
                    {brokerOptions.map((broker) => (
                      <option key={broker} value={broker}>
                        {broker}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  交易策略
                  <select
                    value={profileForm.trade_strategy}
                    onChange={(event) =>
                      setProfileForm((current) => ({ ...current, trade_strategy: event.target.value }))
                    }
                  >
                    <option value="">未选择</option>
                    {tradeStrategyOptions.map((strategy) => (
                      <option key={strategy} value={strategy}>
                        {strategy}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <label>
                持仓备注
                <textarea
                  rows={3}
                  value={profileForm.position_note}
                  onChange={(event) =>
                    setProfileForm((current) => ({ ...current, position_note: event.target.value }))
                  }
                />
              </label>
            </section>
          </form>

          <section className="profile-section">
            <div className="panel-title">
              <h2>持仓历史</h2>
              <span>{profile?.holding_history.length ?? 0} 条</span>
            </div>
            <div className="holding-history-table">
              <table>
                <thead>
                  <tr>
                    <th>原更新时间</th>
                    <th>原持仓数量</th>
                    <th>原平均成本</th>
                    <th>原券商</th>
                    <th>原策略</th>
                    <th>原备注</th>
                  </tr>
                </thead>
                <tbody>
                  {profile?.holding_history.map((history) => (
                    <tr key={history.id}>
                      <td>{formatDateTime(history.updated_at)}</td>
                      <td>{history.quantity}</td>
                      <td>{formatMoney(history.average_cost)}</td>
                      <td>{history.broker || "-"}</td>
                      <td>{history.trade_strategy || "-"}</td>
                      <td>{history.position_note || "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!isLoading && profile?.holding_history.length === 0 ? (
                <div className="empty-state">暂无持仓变更历史</div>
              ) : null}
            </div>
          </section>

          <section className="profile-section">
            <div className="panel-title">
              <h2>交易记录</h2>
              <span>{profile?.trades.length ?? 0} 条</span>
            </div>
            <form className="trade-form" onSubmit={handleAddTrade}>
              <div className="trade-type-options">
                {tradeTypeOptions.map((option) => (
                  <label className="trade-type-choice" key={option.value}>
                    <input
                      checked={tradeForm.trade_type === option.value}
                      name="trade-type"
                      onChange={() =>
                        setTradeForm((current) => ({
                          ...current,
                          trade_type: option.value
                        }))
                      }
                      type="radio"
                      value={option.value}
                    />
                    {option.label}
                  </label>
                ))}
              </div>
              <input
                type="date"
                value={tradeForm.trade_date}
                onChange={(event) => setTradeForm((current) => ({ ...current, trade_date: event.target.value }))}
              />
              <input
                min="0"
                placeholder="价格"
                required
                step="0.001"
                type="number"
                value={tradeForm.price}
                onChange={(event) => setTradeForm((current) => ({ ...current, price: event.target.value }))}
              />
              <input
                min="0"
                placeholder="数量"
                required
                step="1"
                type="number"
                value={tradeForm.quantity}
                onChange={(event) => setTradeForm((current) => ({ ...current, quantity: event.target.value }))}
              />
              <div className="trade-amount-preview">金额 {formatMoney(tradeAmount)}</div>
              <input
                placeholder="原因"
                value={tradeForm.reason}
                onChange={(event) => setTradeForm((current) => ({ ...current, reason: event.target.value }))}
              />
              <button className="secondary-button trade-add-button" disabled={isAddingTrade} title="添加交易" type="submit">
                <Plus size={16} />
              </button>
            </form>
            <div className="trade-list">
              {profile?.trades.map((trade) => (
                <div className="trade-row" key={trade.id}>
                  <strong className={trade.trade_type === "buy" ? "up" : "down"}>
                    {trade.trade_type === "buy" ? "买入" : "卖出"}
                  </strong>
                  <span>{trade.trade_date}</span>
                  <span>{formatMoney(trade.price)} × {trade.quantity}</span>
                  <span>金额 {formatMoney(trade.amount)}</span>
                  <span>{trade.reason || "-"}</span>
                  <button
                    className="icon-button danger-icon"
                    disabled={deletingTradeId === trade.id}
                    onClick={() => void handleDeleteTrade(trade.id)}
                    title="删除交易"
                    type="button"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              ))}
              {!isLoading && profile?.trades.length === 0 ? <div className="empty-state">暂无交易记录</div> : null}
            </div>
          </section>
        </div>
      </section>
    </div>
  );
}
