import { CheckCircle2, CircleAlert, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import {
  getConfigStatus,
  updateBarkNotificationConfig,
  updateRealtimeQuoteCacheConfig,
  updateTushareRtKConfig,
  type ConfigStatus,
  type ConfigStatusItem
} from "../services/api";

export function SettingsPage() {
  const [items, setItems] = useState<ConfigStatusItem[]>([]);
  const [config, setConfig] = useState<ConfigStatus | null>(null);
  const [rtKEnabled, setRtKEnabled] = useState(false);
  const [realtimeCacheEnabled, setRealtimeCacheEnabled] = useState(true);
  const [barkNotificationEnabled, setBarkNotificationEnabled] = useState(true);
  const [savingSwitch, setSavingSwitch] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setLoading(true);
    getConfigStatus()
      .then((response) => {
        if (!isMounted) {
          return;
        }
        setItems(response.items);
        setConfig(response);
        setRtKEnabled(response.tushare_rt_k_enabled);
        setRealtimeCacheEnabled(response.realtime_quote_cache_enabled);
        setBarkNotificationEnabled(response.bark_notification_enabled);
        setError(null);
      })
      .catch((err: Error) => {
        if (!isMounted) {
          return;
        }
        setError(err.message);
      })
      .finally(() => {
        if (isMounted) {
          setLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  const handleRtKChange = (enabled: boolean) => {
    const previousValue = rtKEnabled;
    setRtKEnabled(enabled);
    setSavingSwitch("tushare_rt_k");
    setSaveMessage(null);
    updateTushareRtKConfig(enabled)
      .then((response) => {
        setItems(response.items);
        setConfig(response);
        setRtKEnabled(response.tushare_rt_k_enabled);
        setSaveMessage("Tushare rt_k 配置已更新");
        setError(null);
      })
      .catch((err: Error) => {
        setRtKEnabled(previousValue);
        setError(err.message);
      })
      .finally(() => {
        setSavingSwitch(null);
      });
  };

  const handleRealtimeCacheChange = (enabled: boolean) => {
    const previousValue = realtimeCacheEnabled;
    setRealtimeCacheEnabled(enabled);
    setSavingSwitch("realtime_quote_cache");
    setSaveMessage(null);
    updateRealtimeQuoteCacheConfig(enabled)
      .then((response) => {
        setItems(response.items);
        setConfig(response);
        setRealtimeCacheEnabled(response.realtime_quote_cache_enabled);
        setSaveMessage("实时行情公共缓存配置已更新");
        setError(null);
      })
      .catch((err: Error) => {
        setRealtimeCacheEnabled(previousValue);
        setError(err.message);
      })
      .finally(() => {
        setSavingSwitch(null);
      });
  };

  const handleBarkNotificationChange = (enabled: boolean) => {
    const previousValue = barkNotificationEnabled;
    setBarkNotificationEnabled(enabled);
    setSavingSwitch("bark_notification");
    setSaveMessage(null);
    updateBarkNotificationConfig(enabled)
      .then((response) => {
        setItems(response.items);
        setConfig(response);
        setBarkNotificationEnabled(response.bark_notification_enabled);
        setSaveMessage("Bark 通知配置已更新");
        setError(null);
      })
      .catch((err: Error) => {
        setBarkNotificationEnabled(previousValue);
        setError(err.message);
      })
      .finally(() => {
        setSavingSwitch(null);
      });
  };

  const providerSources = config?.provider_sources ?? [];

  return (
    <>
      <PageHeader title="设置" eyebrow="数据源、报告时间、AI 分析方向与通知渠道" />
      <section className="settings-grid">
        <div className="panel">
          <div className="panel-title">
            <h2>关键配置状态</h2>
          </div>
          {loading ? (
            <div className="config-state muted">
              <Loader2 size={18} />
              <span>读取配置状态</span>
            </div>
          ) : null}
          {error ? <p className="error-text">{error}</p> : null}
          {!loading && !error ? (
            <div className="config-list">
              {items.map((item) => (
                <div className="config-row" key={item.key}>
                  <div className={item.configured ? "config-state ready" : "config-state missing"}>
                    {item.configured ? <CheckCircle2 size={18} /> : <CircleAlert size={18} />}
                    <span>{item.configured ? "已配置" : "未配置"}</span>
                  </div>
                  <div>
                    <strong>{item.label}</strong>
                    {item.detail ? <small>{item.detail}</small> : null}
                  </div>
                </div>
              ))}
            </div>
          ) : null}
        </div>
        <div className="panel">
          <div className="panel-title"><h2>数据源</h2></div>
          <div className="readonly-list">
            <div>
              <strong>Provider Sources</strong>
              <span>{providerSources.length ? providerSources.join(" → ") : "未启用数据源"}</span>
            </div>
          </div>
          <div className="settings-control-row">
            <div>
              <strong>Tushare rt_k 实时接口</strong>
              <span>开启前请确认 Tushare 账号已有 rt_k 权限</span>
            </div>
            <label className="realtime-switch">
              <span>{rtKEnabled ? "启用" : "停用"}</span>
              <input
                checked={rtKEnabled}
                disabled={loading || Boolean(savingSwitch)}
                onChange={(event) => handleRtKChange(event.target.checked)}
                type="checkbox"
              />
              <span className="realtime-switch-track" aria-hidden="true" />
            </label>
          </div>
          <div className="settings-control-row">
            <div>
              <strong>实时行情公共缓存</strong>
              <span>关闭后实时接口会跳过 ProviderManager 公共缓存</span>
            </div>
            <label className="realtime-switch">
              <span>{realtimeCacheEnabled ? "启用" : "停用"}</span>
              <input
                checked={realtimeCacheEnabled}
                disabled={loading || Boolean(savingSwitch)}
                onChange={(event) => handleRealtimeCacheChange(event.target.checked)}
                type="checkbox"
              />
              <span className="realtime-switch-track" aria-hidden="true" />
            </label>
          </div>
          {savingSwitch && savingSwitch !== "bark_notification" ? <p className="muted-text">保存中</p> : null}
          {saveMessage && saveMessage !== "Bark 通知配置已更新" ? <p className="success-text">{saveMessage}</p> : null}
        </div>
        <div className="panel">
          <div className="panel-title"><h2>通知</h2></div>
          <div className="settings-control-row">
            <div>
              <strong>Bark 通知</strong>
              <span>开启后调试测试与重点关注监控提醒会发送 Bark</span>
            </div>
            <label className="realtime-switch">
              <span>{barkNotificationEnabled ? "启用" : "停用"}</span>
              <input
                checked={barkNotificationEnabled}
                disabled={loading || Boolean(savingSwitch)}
                onChange={(event) => handleBarkNotificationChange(event.target.checked)}
                type="checkbox"
              />
              <span className="realtime-switch-track" aria-hidden="true" />
            </label>
          </div>
          <div className="readonly-list">
            <div>
              <strong>Bark Key</strong>
              <span>仅在服务端环境变量中配置</span>
            </div>
            <div>
              <strong>报告邮箱</strong>
              <span>通过 SMTP 配置状态确认</span>
            </div>
          </div>
          {savingSwitch === "bark_notification" ? <p className="muted-text">保存中</p> : null}
          {saveMessage === "Bark 通知配置已更新" ? <p className="success-text">{saveMessage}</p> : null}
        </div>
        <div className="panel">
          <div className="panel-title"><h2>报告时间</h2></div>
          <label>午间报告<input defaultValue="11:40" /></label>
          <label>盘后报告<input defaultValue="15:35" /></label>
        </div>
        <div className="panel">
          <div className="panel-title"><h2>AI 分析方向</h2></div>
          <label>整体风格<select><option>均衡</option><option>保守</option><option>积极</option></select></label>
          <label>重点关注<input defaultValue="风险、政策、资金流、基本面" /></label>
        </div>
      </section>
    </>
  );
}
