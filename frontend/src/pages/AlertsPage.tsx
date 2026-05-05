import { PageHeader } from "../components/PageHeader";
import { alerts } from "../services/mockData";

export function AlertsPage() {
  return (
    <>
      <PageHeader title="提醒" eyebrow="异动检测与 Bark 推送记录" action="添加规则" />
      <section className="panel">
        <div className="stack">
          {alerts.map((alert) => (
            <article className={`alert-row ${alert.level}`} key={alert.title}>
              <strong>{alert.title}</strong>
              <span>{alert.detail}</span>
            </article>
          ))}
        </div>
      </section>
    </>
  );
}
