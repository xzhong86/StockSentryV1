import {
  Bell,
  Bot,
  BriefcaseBusiness,
  ChartCandlestick,
  ClipboardList,
  FileText,
  LayoutDashboard,
  Settings,
  ShieldCheck
} from "lucide-react";
import { useMemo, useState } from "react";
import { AlertsPage } from "./pages/AlertsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { PortfolioPage } from "./pages/PortfolioPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { StrategiesPage } from "./pages/StrategiesPage";
import { WatchlistPage } from "./pages/WatchlistPage";
import { LoginPage } from "./pages/LoginPage";
import { clearSession, loadSession, type Session } from "./services/api";

const nav = [
  { id: "dashboard", label: "看板", icon: LayoutDashboard },
  { id: "watchlist", label: "关注池", icon: ChartCandlestick },
  { id: "portfolio", label: "持仓", icon: BriefcaseBusiness },
  { id: "strategies", label: "策略", icon: ShieldCheck },
  { id: "reports", label: "报告", icon: FileText },
  { id: "alerts", label: "提醒", icon: Bell },
  { id: "settings", label: "设置", icon: Settings }
];

export function App() {
  const [active, setActive] = useState("dashboard");
  const [session, setSession] = useState<Session | null>(() => loadSession());
  const Page = useMemo(() => {
    switch (active) {
      case "watchlist":
        return WatchlistPage;
      case "portfolio":
        return PortfolioPage;
      case "strategies":
        return StrategiesPage;
      case "reports":
        return ReportsPage;
      case "alerts":
        return AlertsPage;
      case "settings":
        return SettingsPage;
      default:
        return DashboardPage;
    }
  }, [active]);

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
        <Page />
      </main>
    </div>
  );
}
