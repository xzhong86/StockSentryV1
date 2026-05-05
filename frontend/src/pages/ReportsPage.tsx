import { PageHeader } from "../components/PageHeader";
import { reports } from "../services/mockData";

export function ReportsPage() {
  return (
    <>
      <PageHeader title="报告" eyebrow="午间、盘后与特殊事件报告归档" action="生成报告" />
      <section className="report-list">
        {reports.map((report) => (
          <article className="report-card" key={report.title}>
            <span>{report.type}</span>
            <h2>{report.title}</h2>
            <p>AI 将结合关注理由、持仓、券商策略记录、市场数据和新闻公告生成复核提示。</p>
            <small>{report.time} · {report.status}</small>
          </article>
        ))}
      </section>
    </>
  );
}
