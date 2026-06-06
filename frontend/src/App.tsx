import {
  Bell,
  Bot,
  BriefcaseBusiness,
  Bug,
  ChartCandlestick,
  FileText,
  LayoutDashboard,
  Radar,
  Settings,
  Search,
  UploadCloud
} from "lucide-react";
import { useState } from "react";
import { AlertsPage } from "./pages/AlertsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DebugPage } from "./pages/DebugPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { WatchlistPage } from "./pages/WatchlistPage";
import { LoginPage } from "./pages/LoginPage";
import { InfoImportPage } from "./pages/InfoImportPage";
import { MonitorPage } from "./pages/MonitorPage";
import { StockDetailPage } from "./pages/StockDetailPage";
import { clearSession, loadSession, type Session } from "./services/api";

const nav = [
  { id: "dashboard", label: "看板", icon: LayoutDashboard },
  { id: "watchlist", label: "关注池", icon: ChartCandlestick },
  { id: "stock-detail", label: "个股", icon: Search },
  { id: "portfolio", label: "持仓", icon: BriefcaseBusiness },
  { id: "monitor", label: "监控", icon: Radar },
  { id: "reports", label: "报告", icon: FileText },
  { id: "alerts", label: "提醒", icon: Bell },
  { id: "info-import", label: "信息导入", icon: UploadCloud },
  { id: "debug", label: "调试", icon: Bug },
  { id: "settings", label: "设置", icon: Settings }
];

export function App() {
  const [active, setActive] = useState("dashboard");
  const [session, setSession] = useState<Session | null>(() => loadSession());
  const [selectedStockId, setSelectedStockId] = useState<number | null>(null);
  const [stockDetailScrollRequest, setStockDetailScrollRequest] = useState(0);

  function viewStockDetail(stockId: number) {
    setSelectedStockId(stockId);
    setStockDetailScrollRequest((value) => value + 1);
    setActive("stock-detail");
  }

  if (!session) {
    return <LoginPage onLogin={setSession} />;
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Bot size={20} /></div>
          <div>
            <strong>StockSentry</strong>
            <span>A 股个人投资助手</span>
          </div>
        </div>
        <nav>
          {nav.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                className={active === item.id ? "nav-item active" : "nav-item"}
                onClick={() => setActive(item.id)}
                title={item.label}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="sidebar-user">
          <span>{session.user.display_name || session.user.username}</span>
          <button
            type="button"
            onClick={() => {
              clearSession();
              setSession(null);
            }}
          >
            退出
          </button>
        </div>
      </aside>
      <main className="main">
        {active === "watchlist" ? (
          <WatchlistPage
            onViewStock={viewStockDetail}
          />
        ) : null}
        {active === "stock-detail" ? (
          <StockDetailPage
            basicInfoScrollRequest={stockDetailScrollRequest}
            selectedStockId={selectedStockId}
          />
        ) : null}
        {active === "portfolio" ? <PortfolioPage onViewStock={viewStockDetail} /> : null}
        {active === "info-import" ? <InfoImportPage /> : null}
        {active === "reports" ? <ReportsPage /> : null}
        {active === "monitor" ? (
          <MonitorPage
            onViewStock={viewStockDetail}
          />
        ) : null}
        {active === "alerts" ? <AlertsPage /> : null}
        {active === "debug" ? <DebugPage /> : null}
        {active === "settings" ? <SettingsPage /> : null}
        {active === "dashboard" ? <DashboardPage /> : null}
      </main>
    </div>
  );
}
