import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bot,
  Boxes,
  CheckCircle2,
  ClipboardList,
  Factory,
  Gauge,
  RefreshCw,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  analyticsApi,
  automationApi,
  extractErrorMessage,
  maintenanceApi,
  unwrapList,
} from "../services/api";
import {
  Card,
  ErrorAlert,
  LoadingState,
  PageHeader,
  StatCard,
  StatusBadge,
} from "../components/UI";

export default function OverviewDashboardPage() {
  const [kpis, setKpis] = useState(null);
  const [prodAnalytics, setProdAnalytics] = useState(null);
  const [health, setHealth] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const [kRes, pRes, hRes, aRes] = await Promise.all([
        analyticsApi.kpis(),
        analyticsApi.production({ days: 14 }),
        maintenanceApi.health(),
        automationApi.approvals({ status: "PENDING" }),
      ]);
      setKpis(kRes.data);
      setProdAnalytics(pRes.data);
      setHealth(hRes.data.machines || []);
      setApprovals(unwrapList(aRes.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load dashboard telemetry"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  if (loading) return <LoadingState message="Loading live enterprise KPIs..." />;

  return (
    <div>
      <PageHeader
        title="Enterprise Operations Overview"
        subtitle="Real-time KPIs aggregated from SAP ERP, ML predictive models, AI agents, and Celery automation"
        actions={
          <button onClick={loadData} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />

      <ErrorAlert message={error} onRetry={loadData} />

      {kpis && (
        <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            label="Total Production"
            value={kpis.total_production.actual_qty.toLocaleString()}
            sublabel={`Planned: ${kpis.total_production.planned_qty.toLocaleString()} | Loss: ${kpis.total_production.loss_qty.toLocaleString()}`}
            icon={Factory}
            tone="blue"
          />
          <StatCard
            label="Production Efficiency"
            value={`${kpis.production_efficiency_pct}%`}
            sublabel={`Scrap Units: ${kpis.total_production.scrap_qty}`}
            icon={Gauge}
            tone="emerald"
          />
          <StatCard
            label="Inventory Status"
            value={`${kpis.inventory_status.low_stock_count} Low Stock`}
            sublabel={`${kpis.inventory_status.total_skus} SKUs | Value: $${kpis.inventory_status.total_value_usd.toLocaleString()}`}
            icon={Boxes}
            tone={kpis.inventory_status.low_stock_count > 0 ? "amber" : "emerald"}
          />
          <StatCard
            label="Pending Purchase Requisitions"
            value={kpis.pending_purchase_requisitions}
            sublabel="Awaiting procurement approval/PO"
            icon={ClipboardList}
            tone="violet"
          />
          <StatCard
            label="Machine Downtime"
            value={`${kpis.machine_downtime.total_minutes} min`}
            sublabel={`${kpis.machine_downtime.breakdown_count} recorded breakdown(s)`}
            icon={Activity}
            tone="rose"
          />
          <StatCard
            label="Maintenance Alerts"
            value={kpis.maintenance_alerts.total_active}
            sublabel={`ML: ${kpis.maintenance_alerts.open_ml_alerts} | SAP: ${kpis.maintenance_alerts.open_sap_notifications}`}
            icon={AlertTriangle}
            tone="amber"
          />
          <StatCard
            label="AI Agent Executions"
            value={kpis.ai_agent_executions}
            sublabel="LangGraph multi-agent runs"
            icon={Bot}
            tone="blue"
          />
          <StatCard
            label="Automation Success Rate"
            value={
              kpis.automation_success_rate === null
                ? "No runs yet"
                : `${kpis.automation_success_rate}%`
            }
            sublabel={`${kpis.automation_runs_total} total automation execution(s)`}
            icon={CheckCircle2}
            tone="emerald"
          />
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card
          title="14-Day Production Output vs. Planned"
          subtitle="Live SAP PP production orders"
          className="lg:col-span-2"
        >
          {prodAnalytics?.daily_trend?.length ? (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={prodAnalytics.daily_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend />
                  <Area
                    type="monotone"
                    dataKey="planned_qty"
                    name="Planned Qty"
                    stroke="#64748b"
                    fill="#64748b"
                    fillOpacity={0.15}
                  />
                  <Area
                    type="monotone"
                    dataKey="actual_qty"
                    name="Actual Qty"
                    stroke="#2563eb"
                    fill="#2563eb"
                    fillOpacity={0.25}
                  />
                  <Area
                    type="monotone"
                    dataKey="loss_qty"
                    name="Loss Qty"
                    stroke="#e11d48"
                    fill="#e11d48"
                    fillOpacity={0.2}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="py-12 text-center text-sm text-slate-400">
              No production records found. Run SAP seeder to populate plant orders.
            </p>
          )}
        </Card>

        <Card
          title="Pending Approvals"
          subtitle="Human-in-the-loop SAP write gates"
          action={
            <Link to="/approvals" className="text-xs font-semibold text-blue-600 hover:underline">
              Open Center
            </Link>
          }
        >
          <div className="space-y-3">
            {approvals.length === 0 ? (
              <p className="py-6 text-center text-sm text-slate-400">
                No pending approval requests.
              </p>
            ) : (
              approvals.slice(0, 5).map((a) => (
                <div
                  key={a.id}
                  className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900 dark:text-white">
                      {a.approval_reference}
                    </span>
                    <StatusBadge value={a.status} />
                  </div>
                  <p className="mt-1 font-medium text-slate-700 dark:text-slate-300">{a.title}</p>
                  <p className="mt-0.5 text-slate-500">{a.target_entity_id}</p>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      <Card
        title="Equipment ML Health Snapshot"
        subtitle="PyTorch failure risk & Isolation Forest anomaly scores"
        className="mt-6"
        action={
          <Link to="/maintenance" className="text-xs font-semibold text-blue-600 hover:underline">
            View Maintenance
          </Link>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-4">Equipment</th>
                <th className="py-2 pr-4">SAP Status</th>
                <th className="py-2 pr-4">Health Score</th>
                <th className="py-2 pr-4">Failure Risk</th>
                <th className="py-2 pr-4">Anomaly</th>
                <th className="py-2">Est. RUL</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {health.map((m) => (
                <tr key={m.equipment_id}>
                  <td className="py-2.5 pr-4 font-medium">
                    {m.equipment_id} – {m.name}
                  </td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge value={m.sap_status} />
                  </td>
                  <td className="py-2.5 pr-4 font-semibold">{m.health_score}%</td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge value={m.risk_level} /> ({(m.failure_probability * 100).toFixed(1)}%)
                  </td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge value={m.is_anomaly ? "CRITICAL" : "HEALTHY"} />
                  </td>
                  <td className="py-2.5">{m.estimated_rul_hours} hrs</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
