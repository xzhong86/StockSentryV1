import { useEffect, useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { AlertEvent, listAlertEvents } from "../services/api";

const severityLabels: Record<string, string> = {
  info: "信息",
  watch: "关注",
  warning: "异常",
  critical: "紧急"
};

export function AlertsPage() {
  const [events, setEvents] = useState<AlertEvent[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setIsLoading(true);
    listAlertEvents()
      .then((nextEvents) => {
        if (!isMounted) {
          return;
        }
        setEvents(nextEvents);
        setError(null);
      })
      .catch((err: Error) => {
        if (isMounted) {
          setError(err.message);
        }
      })
      .finally(() => {
        if (isMounted) {
          setIsLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, []);

  return (
    <>
      <PageHeader title="提醒" eyebrow="已触发的异动事件与通知记录" />
      <section className="panel">
        <div className="panel-title">
          <h2>提醒历史</h2>
          <span>{events.length} 条</span>
        </div>
        {error ? <div className="error-text">{error}</div> : null}
        <div className="stack">
          {events.map((alert) => (
            <article className={`alert-row ${alert.severity}`} key={alert.id}>
              <strong>{alert.title}</strong>
              <span>{alert.message}</span>
              <small>
                {severityLabels[alert.severity]} · {alert.stock?.ts_code ?? "全局"} · {formatDateTime(alert.event_time)}
              </small>
            </article>
          ))}
          {events.length === 0 && !isLoading ? <div className="empty-state">暂无提醒历史</div> : null}
          {isLoading ? <div className="empty-state">加载中</div> : null}
        </div>
      </section>
    </>
  );
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit"
  }).format(new Date(value));
}
