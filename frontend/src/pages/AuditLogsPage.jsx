import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { auditApi, extractErrorMessage, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

const AUDIT_TABS = [
  { id: "activities", label: "User Activities" },
  { id: "sap", label: "SAP Transactions" },
  { id: "agents", label: "AI Agent Executions" },
  { id: "approvals", label: "Approval History" },
  { id: "automations", label: "Automation Jobs" },
];

export default function AuditLogsPage() {
  const [tab, setTab] = useState("activities");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadLogs = async (activeTab = tab) => {
    setLoading(true);
    setError("");
    try {
      const fnMap = {
        activities: auditApi.activities,
        sap: auditApi.sapTransactions,
        agents: auditApi.agentExecutions,
        approvals: auditApi.approvals,
        automations: auditApi.automations,
      };
      const res = await fnMap[activeTab]();
      setRows(unwrapList(res.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load audit logs (Manager/Admin required)"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLogs(tab);
  }, [tab]);

  return (
    <div>
      <PageHeader
        title="Immutable Audit Logs"
        subtitle="Tamper-resistant audit trails across user actions, SAP transactions, AI agents, approvals, and Celery jobs"
        actions={
          <button onClick={() => loadLogs(tab)} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />
      <ErrorAlert message={error} onRetry={() => loadLogs(tab)} />

      <div className="mb-5 flex flex-wrap gap-2">
        {AUDIT_TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              tab === t.id
                ? "bg-blue-600 text-white"
                : "border border-slate-300 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      <Card title={`${AUDIT_TABS.find((t) => t.id === tab)?.label} (${rows.length})`}>
        {loading ? (
          <LoadingState message="Loading audit entries..." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Actor / Job</th>
                  <th className="py-2 pr-3">Action / Operation</th>
                  <th className="py-2 pr-3">Target</th>
                  <th className="py-2">Status / Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-3 whitespace-nowrap">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="py-2 pr-3 font-medium">
                      {r.actor_email || r.requested_by_email || r.job_name}
                    </td>
                    <td className="py-2 pr-3 font-mono">
                      {r.action || r.operation || r.action_type || r.trigger_type}
                    </td>
                    <td className="py-2 pr-3">
                      {r.path || r.entity_id || r.agent_name || r.approval_id || r.idempotency_key}
                    </td>
                    <td className="py-2">
                      <StatusBadge
                        value={r.status || r.decision || r.status_code || "INFO"}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
