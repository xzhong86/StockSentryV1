import { CheckCircle2, CircleAlert, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { getConfigStatus, type ConfigStatusItem } from "../services/api";

export function SettingsPage() {
  const [items, setItems] = useState<ConfigStatusItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setLoading(true);
    getConfigStatus()
      .then((response) => {
        if (!isMounted) {
          return;
        }
        setItems(response.items);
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
          <div className="panel-title"><h2>报告时间</h2></div>
          <label>午间报告<input defaultValue="11:40" /></label>
          <label>盘后报告<input defaultValue="15:35" /></label>
        </div>
        <div className="panel">
          <div className="panel-title"><h2>AI 分析方向</h2></div>
          <label>整体风格<select><option>均衡</option><option>保守</option><option>积极</option></select></label>
          <label>重点关注<input defaultValue="风险、政策、资金流、基本面" /></label>
        </div>
        <div className="panel">
          <div className="panel-title"><h2>通知</h2></div>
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
        </div>
      </section>
    </>
  );
}
