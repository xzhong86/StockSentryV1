import { PageHeader } from "../components/PageHeader";
import { holdings } from "../services/mockData";

export function PortfolioPage() {
  return (
    <>
      <PageHeader title="持仓" eyebrow="成本、盈亏与手动交易记录" action="记录交易" />
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>股票</th>
              <th>现价</th>
              <th>成本</th>
              <th>涨跌幅</th>
              <th>浮动盈亏</th>
            </tr>
          </thead>
          <tbody>
            {holdings.map((item) => (
              <tr key={item.code}>
                <td><strong>{item.name}</strong><span>{item.code}</span></td>
                <td>{item.price.toFixed(2)}</td>
                <td>{item.cost.toFixed(2)}</td>
                <td className={item.change >= 0 ? "up" : "down"}>{item.change}%</td>
                <td className={item.pnl >= 0 ? "up" : "down"}>{item.pnl.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
