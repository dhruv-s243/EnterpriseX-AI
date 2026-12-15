import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { agentsApi, extractErrorMessage, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function AgentManagementPage() {
  const { isAdmin } = useAuth();
  const [agents, setAgents] = useState([]);
  const [tools, setTools] = useState([]);
  const [executions, setExecutions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const [regRes, toolsRes, execRes] = await Promise.all([
        agentsApi.registry(),
        agentsApi.tools(),
        agentsApi.executions(),
      ]);
      setAgents(unwrapList(regRes.data));
      setTools(toolsRes.data.tools || []);
      setExecutions(unwrapList(execRes.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load AI agents"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const toggleAgent = async (agent) => {
    try {
      await agentsApi.updateAgent(agent.id, { is_enabled: !agent.is_enabled });
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update agent"));
    }
  };

  if (loading) return <LoadingState message="Loading LangGraph agent registry..." />;

  return (
    <div>
      <PageHeader
        title="AI Agent Management"
        subtitle="LangGraph specialized agent registry, allowlisted tools, and execution trace history"
        actions={
          <button onClick={loadData} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />
      <ErrorAlert message={error} onRetry={loadData} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title={`Specialized Agents (${agents.length})`}>
          <div className="space-y-3">
            {agents.map((a) => (
              <div
                key={a.id}
                className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
              >
                <div>
                  <p className="font-semibold text-sm text-slate-900 dark:text-white">{a.name}</p>
                  <p className="mt-0.5 text-slate-500">{a.description}</p>
                  <p className="mt-1 font-mono text-[11px] text-blue-600 dark:text-blue-400">
                    Tools: {(a.allowed_tools || []).join(", ") || "Validation only"}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <StatusBadge value={a.is_enabled ? "SUCCESS" : "DENIED"} />
                  {isAdmin && (
                    <button
                      onClick={() => toggleAgent(a)}
                      className="text-xs font-medium text-blue-600 hover:underline"
                    >
                      {a.is_enabled ? "Disable" : "Enable"}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card title={`Tool Allowlist (${tools.length})`}>
          <div className="space-y-2.5 max-h-[500px] overflow-y-auto">
            {tools.map((t) => (
              <div
                key={t.name}
                className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-900 dark:text-white">
                    {t.name}
                  </span>
                  <StatusBadge value={t.operation_type} />
                </div>
                <p className="mt-1 text-slate-500">{t.description}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card title="Recent Agent Executions" className="mt-6">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">Query</th>
                <th className="py-2 pr-3">Intent</th>
                <th className="py-2 pr-3">LLM</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {executions.map((ex) => (
                <tr key={ex.id}>
                  <td className="py-2.5 pr-3 max-w-md truncate">{ex.user_query}</td>
                  <td className="py-2.5 pr-3 text-xs font-mono">{ex.detected_intent}</td>
                  <td className="py-2.5 pr-3 text-xs">{ex.llm_provider}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={ex.status} />
                  </td>
                  <td className="py-2.5 text-xs">{ex.latency_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
