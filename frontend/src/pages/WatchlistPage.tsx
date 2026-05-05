import { PageHeader } from "../components/PageHeader";

const rows = [
  ["000001.SZ", "平安银行", "持仓", "高", "银行估值修复，关注息差和地产链风险"],
  ["600519.SH", "贵州茅台", "长期", "高", "消费龙头，重点关注批价和渠道库存"],
  ["300750.SZ", "宁德时代", "网格", "中", "新能源反弹观察，关注资金流和海外订单"],
  ["688981.SH", "中芯国际", "观察", "中", "半导体国产替代，关注政策和产能利用率"]
];

export function WatchlistPage() {
  return (
    <>
      <PageHeader title="关注池" eyebrow="股票分组、标签与 AI 分析方向" action="添加股票" />
      <section className="panel">
        <table>
          <thead>
            <tr>
              <th>代码</th>
              <th>名称</th>
              <th>分组</th>
              <th>关注等级</th>
              <th>关注理由</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row[0]}>
                {row.map((cell) => <td key={cell}>{cell}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
