export const holdings = [
  { code: "000001.SZ", name: "平安银行", price: 10.82, change: 1.12, cost: 10.35, pnl: 454.8 },
  { code: "600519.SH", name: "贵州茅台", price: 1698.4, change: -0.64, cost: 1712.0, pnl: -408.0 },
  { code: "300750.SZ", name: "宁德时代", price: 202.7, change: 2.36, cost: 188.2, pnl: 2900.0 }
];

export const alerts = [
  { level: "watch", title: "宁德时代接近网格上沿", detail: "当前价距 205.00 仅 1.12%" },
  { level: "warning", title: "贵州茅台出现放量下跌", detail: "成交额较 20 日均值放大 68%" },
  { level: "info", title: "午间报告待生成", detail: "计划时间 11:40" }
];

export const reports = [
  { type: "午间", title: "上午持仓表现偏强，新能源链条修复", time: "今天 11:42", status: "completed" },
  { type: "盘后", title: "昨日盘后复盘：防御板块强于成长", time: "昨天 15:38", status: "completed" },
  { type: "事件", title: "贵州茅台放量下跌风险提示", time: "昨天 10:21", status: "sent" }
];

export const strategies = [
  { name: "平安银行", type: "条件买入", target: "10.20", status: "启用", distance: "5.73%" },
  { name: "宁德时代", type: "网格交易", target: "205.00", status: "启用", distance: "1.12%" },
  { name: "贵州茅台", type: "止损提醒", target: "1650.00", status: "启用", distance: "2.93%" }
];

export const chartData = [
  { name: "09:30", value: 100 },
  { name: "10:00", value: 101.1 },
  { name: "10:30", value: 100.6 },
  { name: "11:00", value: 102.2 },
  { name: "11:30", value: 101.8 }
];
