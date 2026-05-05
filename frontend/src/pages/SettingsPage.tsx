import { PageHeader } from "../components/PageHeader";

export function SettingsPage() {
  return (
    <>
      <PageHeader title="设置" eyebrow="数据源、报告时间、AI 分析方向与通知渠道" action="保存设置" />
      <section className="settings-grid">
        <div className="panel">
          <div className="panel-title"><h2>数据源</h2></div>
          <label>Tushare Token<input placeholder="在后端 .env 中配置" /></label>
          <label>AkShare Fallback<select><option>启用</option><option>停用</option></select></label>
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
          <label>Bark Key<input placeholder="Bark device key" /></label>
          <label>报告邮箱<input placeholder="name@example.com" /></label>
        </div>
      </section>
    </>
  );
}
