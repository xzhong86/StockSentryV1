import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MetricCard } from "../components/MetricCard";
import { PageHeader } from "../components/PageHeader";
import { alerts, chartData, holdings, reports, strategies } from "../services/mockData";

export function DashboardPage() {
  return (
    <>
      <PageHeader title="今日看板" eyebrow="2026-05-06 午间交易追踪" action="生成午间报告" />
      <div className="metric-grid">
        <MetricCard label="持仓市值" value="¥ 238,420" meta="较昨日 +1.28%" tone="good" />
        <MetricCard label="浮动盈亏" value="¥ 2,946" meta="3 只持仓，2 只上涨" tone="good" />
        <MetricCard label="策略接近触发" value="2" meta="宁德时代、贵州茅台" tone="neutral" />
        <MetricCard label="风险提醒" value="1" meta="放量下跌需复核" tone="bad" />
      </div>

      <section className="workspace-grid">
        <div className="panel large">
          <div className="panel-title">
            <h2>上午走势</h2>
            <span>关注池综合指数</span>
          </div>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="lineFill" x1="0" x2="0" y1="0" y2="1">
                    <stop offset="5%" stopColor="#2f7d5b" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#2f7d5b" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="name" axisLine={false} tickLine={false} />
                <YAxis hide domain={["dataMin - 1", "dataMax + 1"]} />
                <Tooltip />
                <Area dataKey="value" stroke="#2f7d5b" fill="url(#lineFill)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel">
          <div className="panel-title">
            <h2>最新提醒</h2>
            <span>Bark 待推送</span>
          </div>
          <div className="stack">
            {alerts.map((alert) => (
              <article className={`alert-row ${alert.level}`} key={alert.title}>
                <strong>{alert.title}</strong>
                <span>{alert.detail}</span>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="table-grid">
        <div className="panel">
          <div className="panel-title"><h2>持仓表现</h2></div>
          <table>
            <tbody>
              {holdings.map((item) => (
                <tr key={item.code}>
                  <td><strong>{item.name}</strong><span>{item.code}</span></td>
                  <td>{item.price.toFixed(2)}</td>
                  <td className={item.change >= 0 ? "up" : "down"}>{item.change}%</td>
                  <td className={item.pnl >= 0 ? "up" : "down"}>{item.pnl.toFixed(0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="panel">
          <div className="panel-title"><h2>策略观察</h2></div>
          <table>
            <tbody>
              {strategies.map((item) => (
                <tr key={`${item.name}-${item.type}`}>
                  <td><strong>{item.name}</strong><span>{item.type}</span></td>
                  <td>{item.target}</td>
                  <td>{item.distance}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="panel">
          <div className="panel-title"><h2>报告归档</h2></div>
          <div className="stack">
            {reports.map((report) => (
              <article className="report-row" key={report.title}>
                <span>{report.type}</span>
                <strong>{report.title}</strong>
                <small>{report.time}</small>
              </article>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
