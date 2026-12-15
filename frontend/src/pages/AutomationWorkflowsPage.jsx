import { useEffect, useState } from "react";
import { Play, RefreshCw } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { automationApi, extractErrorMessage, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function AutomationWorkflowsPage() {
  const { isManagerOrAdmin } = useAuth();
  const [workflows, setWorkflows] = useState([]);
  const [executions, setExecutions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [triggeringId, setTriggeringId] = useState(null);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const [wRes, eRes] = await Promise.all([
        automationApi.workflows(),
        automationApi.executions(),
      ]);
      setWorkflows(unwrapList(wRes.data));
      setExecutions(unwrapList(eRes.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load automation workflows"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleTrigger = async (wf) => {
    setTriggeringId(wf.id);
    setError("");
    setMsg("");
    try {
      const res = await automationApi.triggerWorkflow(wf.id, {});
      setMsg(`Executed '${wf.name}': status=${res.data.status} (key=${res.data.idempotency_key})`);
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "Workflow execution failed"));
    } finally {
      setTriggeringId(null);
    }
  };

  if (loading) return <LoadingState message="Loading Celery automation workflows..." />;

  return (
    <div>
      <PageHeader
        title="Automation Workflows (Celery & Redis)"
        subtitle="Scheduled and on-demand enterprise jobs with idempotency protection"
        actions={
          <button onClick={loadData} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />
      <ErrorAlert message={error} onRetry={loadData} />
      {msg && (
        <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300">
          {msg}
        </div>
      )}

      <Card title={`Configured Workflows (${workflows.length})`} className="mb-6">
        <div className="space-y-3">
          {workflows.map((wf) => (
            <div
              key={wf.id}
              className="flex flex-col justify-between gap-3 rounded-lg border border-slate-200 p-4 sm:flex-row sm:items-center dark:border-slate-800"
            >
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="font-semibold text-slate-900 dark:text-white">{wf.name}</h3>
                  <StatusBadge value={wf.is_enabled ? "SUCCESS" : "DENIED"} />
                  {wf.last_status && <StatusBadge value={wf.last_status} />}
                </div>
                <p className="mt-1 text-xs text-slate-500">{wf.description}</p>
                <p className="mt-1 font-mono text-[11px] text-slate-400">
                  Cron: {wf.cron_schedule} | Job Type: {wf.job_type}
                </p>
              </div>
              {isManagerOrAdmin && (
                <button
                  onClick={() => handleTrigger(wf)}
                  disabled={triggeringId === wf.id}
                  className="enterprise-btn-primary shrink-0"
                >
                  <Play className="h-4 w-4" />
                  {triggeringId === wf.id ? "Running..." : "Trigger Now"}
                </button>
              )}
            </div>
          ))}
        </div>
      </Card>

      <Card title="Execution History">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">Workflow</th>
                <th className="py-2 pr-3">Trigger</th>
                <th className="py-2 pr-3">Idempotency Key</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {executions.map((ex) => (
                <tr key={ex.id}>
                  <td className="py-2.5 pr-3 font-medium">{ex.workflow_name}</td>
                  <td className="py-2.5 pr-3 text-xs">{ex.trigger_type}</td>
                  <td className="py-2.5 pr-3 font-mono text-xs">{ex.idempotency_key}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={ex.status} />
                  </td>
                  <td className="py-2.5 text-xs">{ex.duration_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
