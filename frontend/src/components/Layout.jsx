import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Boxes,
  CheckSquare,
  Cpu,
  Database,
  FileBarChart,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldAlert,
  Sun,
  Users,
  Workflow,
  X,
} from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { automationApi, unwrapList } from "../services/api";

const NAV_GROUPS = [
  {
    heading: "Operations & AI",
    items: [
      { to: "/", label: "Overview Dashboard", icon: LayoutDashboard },
      { to: "/copilot", label: "Enterprise AI Copilot", icon: Bot },
      { to: "/sap", label: "SAP ERP Management", icon: Database },
      { to: "/analytics/production", label: "Production Analytics", icon: BarChart3 },
      { to: "/maintenance", label: "Predictive Maintenance", icon: Activity },
      { to: "/inventory", label: "Inventory Management", icon: Boxes },
    ],
  },
  {
    heading: "Knowledge & Agents",
    items: [
      { to: "/knowledge", label: "Knowledge Base", icon: BookOpen },
      { to: "/documents", label: "Document Management", icon: FileText },
      { to: "/agents", label: "AI Agent Management", icon: Cpu },
    ],
  },
  {
    heading: "Automation & Governance",
    items: [
      { to: "/automation", label: "Automation Workflows", icon: Workflow },
      { to: "/approvals", label: "Approval Center", icon: CheckSquare },
      { to: "/reports", label: "Reports", icon: FileBarChart },
      { to: "/audit", label: "Audit Logs", icon: ShieldAlert, roles: ["ADMIN", "MANAGER"] },
    ],
  },
  {
    heading: "Administration",
    items: [
      { to: "/users", label: "User Management", icon: Users, roles: ["ADMIN"] },
      { to: "/settings", label: "System Settings", icon: Settings },
    ],
  },
];

export default function Layout() {
  const { user, theme, toggleTheme, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [showNotifs, setShowNotifs] = useState(false);

  const loadNotifications = () => {
    automationApi
      .notifications()
      .then((res) => setNotifications(unwrapList(res.data)))
      .catch(() => {});
  };

  useEffect(() => {
    loadNotifications();
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const handleMarkRead = async (id) => {
    try {
      await automationApi.markRead(id);
      setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    } catch {
      // ignore
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const sidebarContent = (
    <div className="flex h-full flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <div className="flex h-16 items-center justify-between border-b border-slate-200 px-4 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white font-bold">
            EX
          </div>
          <div>
            <p className="text-sm font-bold text-slate-900 dark:text-white">EnterpriseX AI</p>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">Industrial Automation</p>
          </div>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="rounded-lg p-1 text-slate-500 lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {NAV_GROUPS.map((group) => {
          const visibleItems = group.items.filter(
            (item) => !item.roles || item.roles.includes(user?.role)
          );
          if (!visibleItems.length) return null;
          return (
            <div key={group.heading}>
              <p className="mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                {group.heading}
              </p>
              <div className="space-y-0.5">
                {visibleItems.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === "/"}
                    onClick={() => setSidebarOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                        isActive
                          ? "bg-blue-50 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300"
                          : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/70"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{label}</span>
                  </NavLink>
                ))}
              </div>
            </div>
          );
        })}
      </nav>

      <div className="border-t border-slate-200 p-3 dark:border-slate-800">
        <div className="rounded-lg bg-slate-50 p-2.5 text-xs dark:bg-slate-950">
          <p className="font-semibold text-slate-800 dark:text-slate-200 truncate">
            {user?.full_name}
          </p>
          <p className="text-slate-500 truncate">{user?.email}</p>
          <span className="mt-1 inline-block rounded bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-700 dark:bg-blue-950 dark:text-blue-300">
            {user?.role}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64">{sidebarContent}</div>
          <div className="flex-1 bg-black/50" onClick={() => setSidebarOpen(false)} />
        </div>
      )}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white/90 px-4 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
              SAP S/4HANA Mode: Simulated Mock
            </span>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative">
              <button
                onClick={() => {
                  setShowNotifs((v) => !v);
                  loadNotifications();
                }}
                className="relative rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                title="Notifications"
              >
                <Bell className="h-5 w-5" />
                {unreadCount > 0 && (
                  <span className="absolute right-1 top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>
              {showNotifs && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-xl dark:border-slate-800 dark:bg-slate-900">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Notifications ({unreadCount} unread)
                    </span>
                    <button
                      onClick={() => setShowNotifs(false)}
                      className="text-xs text-slate-400 hover:text-slate-600"
                    >
                      Close
                    </button>
                  </div>
                  <div className="max-h-72 space-y-2 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-400">No notifications</p>
                    ) : (
                      notifications.slice(0, 8).map((n) => (
                        <div
                          key={n.id}
                          onClick={() => !n.is_read && handleMarkRead(n.id)}
                          className={`cursor-pointer rounded-lg border p-2.5 text-xs ${
                            n.is_read
                              ? "border-slate-200 opacity-70 dark:border-slate-800"
                              : "border-blue-200 bg-blue-50/50 dark:border-blue-900 dark:bg-blue-950/30"
                          }`}
                        >
                          <p className="font-semibold text-slate-800 dark:text-slate-100">{n.title}</p>
                          <p className="mt-0.5 text-slate-500 dark:text-slate-400">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <button
              onClick={toggleTheme}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              title="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
            </button>

            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
