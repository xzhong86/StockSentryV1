import { PageHeader } from "../components/PageHeader";
import { strategies } from "../services/mockData";

export function StrategiesPage() {
  return (
    <>
      <PageHeader title="券商策略" eyebrow="手动记录券商 App 中的条件单与网格参数" action="添加策略" />
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>股票</th>
              <th>类型</th>
              <th>目标价</th>
              <th>状态</th>
              <th>距离</th>
            </tr>
          </thead>
          <tbody>
            {strategies.map((item) => (
              <tr key={`${item.name}-${item.type}`}>
                <td>{item.name}</td>
                <td>{item.type}</td>
                <td>{item.target}</td>
                <td>{item.status}</td>
                <td>{item.distance}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
