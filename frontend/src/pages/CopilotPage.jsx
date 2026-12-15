import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bot, CheckCircle2, FileText, Play, Send, Sparkles } from "lucide-react";
import { agentsApi, extractErrorMessage, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

const DEMO_PROMPT =
  "Analyze yesterday's production loss, identify the responsible machines, check maintenance history and prepare a maintenance work order.";

export default function CopilotPage() {
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [query, setQuery] = useState("");
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lastResult, setLastResult] = useState(null);

  const loadConversations = async () => {
    try {
      const res = await agentsApi.conversations();
      const list = unwrapList(res.data);
      setConversations(list);
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load conversations"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadConversations();
  }, []);

  const activeConv = conversations.find((c) => c.id === activeConvId);

  const handleRun = async (promptText) => {
    const q = (promptText ?? query).trim();
    if (!q) return;
    setRunning(true);
    setError("");
    try {
      const res = await agentsApi.executeCopilot({
        query: q,
        conversation_id: activeConvId,
      });
      setLastResult(res.data);
      setActiveConvId(res.data.conversation_id);
      setQuery("");
      await loadConversations();
    } catch (err) {
      setError(extractErrorMessage(err, "Copilot execution failed"));
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <LoadingState message="Loading Enterprise AI Copilot..." />;

  return (
    <div>
      <PageHeader
        title="Enterprise AI Copilot"
        subtitle="Multi-agent LangGraph orchestration across SAP ERP, Hybrid RAG, ML Anomaly Detection, and Approval Gates"
        actions={
          <button
            type="button"
            onClick={() => handleRun(DEMO_PROMPT)}
            disabled={running}
            className="enterprise-btn-primary"
          >
            <Sparkles className="h-4 w-4" />
            Run Production Loss E2E Demo
          </button>
        }
      />

      <ErrorAlert message={error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-4">
        <Card
          title="Sessions"
          action={
            <button
              onClick={() => {
                setActiveConvId(null);
                setLastResult(null);
              }}
              className="text-xs font-semibold text-blue-600 hover:underline"
            >
              + New
            </button>
          }
          className="lg:col-span-1"
        >
          <div className="space-y-2 max-h-[520px] overflow-y-auto">
            {conversations.length === 0 ? (
              <p className="text-xs text-slate-400">No conversations yet.</p>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setActiveConvId(c.id)}
                  className={`w-full rounded-lg border p-2.5 text-left text-xs transition ${
                    c.id === activeConvId
                      ? "border-blue-500 bg-blue-50 dark:bg-blue-950/50"
                      : "border-slate-200 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/50"
                  }`}
                >
                  <p className="font-semibold text-slate-800 dark:text-slate-100 truncate">
                    {c.title}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {c.messages?.length || 0} messages
                  </p>
                </button>
              ))
            )}
          </div>
        </Card>

        <div className="space-y-6 lg:col-span-3">
          <Card title="Copilot Conversation">
            <div className="mb-4 max-h-80 space-y-3 overflow-y-auto pr-1">
              {activeConv?.messages?.length ? (
                activeConv.messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-xl p-3.5 text-sm ${
                      m.role === "USER"
                        ? "ml-8 bg-blue-600 text-white"
                        : "mr-8 border border-slate-200 bg-slate-50 text-slate-800 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-100"
                    }`}
                  >
                    <p className="mb-1 text-[11px] font-semibold uppercase opacity-75">
                      {m.role}
                    </p>
                    <p className="whitespace-pre-wrap">{m.content}</p>
                  </div>
                ))
              ) : (
                <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500 dark:border-slate-700">
                  <Bot className="mx-auto mb-2 h-8 w-8 text-blue-500" />
                  Ask about production losses, machine breakdowns, SAP inventory, or SOPs.
                </div>
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleRun();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask EnterpriseX AI Copilot..."
                className="enterprise-input flex-1"
              />
              <button type="submit" disabled={running} className="enterprise-btn-primary">
                <Send className="h-4 w-4" />
                {running ? "Orchestrating..." : "Send"}
              </button>
            </form>
          </Card>

          {lastResult && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <Card
                title="LangGraph Execution Trace"
                subtitle={`Intent: ${lastResult.intent} | LLM: ${lastResult.llm_provider} (${lastResult.latency_ms}ms)`}
              >
                <div className="space-y-2">
                  {lastResult.execution_trace?.map((step, i) => (
                    <div
                      key={i}
                      className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                    >
                      <div>
                        <span className="font-semibold text-slate-800 dark:text-slate-100">
                          {step.agent_name}
                        </span>
                        <span className="ml-2 text-slate-400">{step.action}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-slate-400">{step.latency_ms}ms</span>
                        <StatusBadge value={step.status} />
                      </div>
                    </div>
                  ))}
                </div>
              </Card>

              <Card title="Governance, Work Order & Citations">
                {lastResult.approval_request && (
                  <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs dark:border-amber-800 dark:bg-amber-950/40">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-amber-900 dark:text-amber-200">
                        Human Approval Required ({lastResult.approval_request.approval_reference})
                      </span>
                      <StatusBadge value={lastResult.approval_request.status} />
                    </div>
                    <p className="mt-1 text-amber-800 dark:text-amber-300">
                      Draft Work Order:{" "}
                      {lastResult.maintenance_recommendation?.work_order_draft?.work_order_number}
                    </p>
                    <Link
                      to="/approvals"
                      className="mt-2 inline-flex items-center gap-1 font-semibold text-blue-600 hover:underline dark:text-blue-400"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Review &amp; Approve in Approval Center
                    </Link>
                  </div>
                )}

                <p className="mb-2 text-xs font-semibold uppercase text-slate-500">
                  RAG Citations ({lastResult.citations?.length || 0})
                </p>
                <div className="space-y-2 max-h-44 overflow-y-auto">
                  {lastResult.citations?.length ? (
                    lastResult.citations.map((c) => (
                      <div
                        key={c.citation_index}
                        className="rounded-lg border border-slate-200 p-2.5 text-xs dark:border-slate-800"
                      >
                        <div className="flex items-center gap-1.5 font-semibold">
                          <FileText className="h-3.5 w-3.5 text-blue-500" />
                          [{c.citation_index}] {c.title} (v{c.version_number})
                        </div>
                        <p className="mt-1 text-slate-500 line-clamp-2">{c.excerpt}</p>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-slate-400">No document citations attached.</p>
                  )}
                </div>
              </Card>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
