import { useEffect, useState } from "react";
import { Check, RefreshCw, X } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { automationApi, extractErrorMessage, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function ApprovalCenterPage() {
  const { isManagerOrAdmin } = useAuth();
  const [approvals, setApprovals] = useState([]);
  const [reasons, setReasons] = useState({});
  const [loading, setLoading] = useState(true);
  const [decidingId, setDecidingId] = useState(null);
  const [error, setError] = useState("");
  const [banner, setBanner] = useState("");

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await automationApi.approvals();
      setApprovals(unwrapList(res.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load approval requests"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleDecision = async (approval, decision) => {
    setDecidingId(approval.id);
    setError("");
    setBanner("");
    try {
      const res = await automationApi.decideApproval(approval.id, {
        decision,
        reason: reasons[approval.id] || `Marked ${decision} via Approval Center`,
      });
      setBanner(
        `Approval ${res.data.approval_reference} ${res.data.status}. ` +
          (res.data.sap_result?.work_order_number
            ? `SAP Work Order ${res.data.sap_result.work_order_number} synced (${res.data.sap_result.sap_sync_status}).`
            : "")
      );
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "Approval decision failed"));
    } finally {
      setDecidingId(null);
    }
  };

  if (loading) return <LoadingState message="Loading Approval Center queue..." />;

  return (
    <div>
      <PageHeader
        title="Human-in-the-Loop Approval Center"
        subtitle="Review, approve, or reject AI-proposed SAP write transactions prior to execution"
        actions={
          <button onClick={loadData} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />

      <ErrorAlert message={error} onRetry={loadData} />
      {banner && (
        <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300">
          {banner}
        </div>
      )}

      <div className="space-y-4">
        {approvals.length === 0 ? (
          <Card>
            <p className="py-8 text-center text-sm text-slate-400">
              No approval requests in queue.
            </p>
          </Card>
        ) : (
          approvals.map((a) => (
            <Card
              key={a.id}
              title={`${a.approval_reference} – ${a.title}`}
              subtitle={`Target: ${a.target_system} | ${a.target_entity_type}: ${a.target_entity_id} | Requested by: ${a.requested_by_email || "system"}`}
              action={<StatusBadge value={a.status} />}
            >
              <p className="mb-3 text-sm text-slate-600 dark:text-slate-300">{a.description}</p>

              <pre className="mb-3 max-h-40 overflow-auto rounded-lg bg-slate-950 p-3 font-mono text-xs text-slate-200">
                {JSON.stringify(a.payload, null, 2)}
              </pre>

              {a.status === "PENDING" ? (
                isManagerOrAdmin ? (
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <input
                      type="text"
                      value={reasons[a.id] || ""}
                      onChange={(e) => setReasons({ ...reasons, [a.id]: e.target.value })}
                      placeholder="Decision notes / justification..."
                      className="enterprise-input flex-1"
                    />
                    <button
                      onClick={() => handleDecision(a, "APPROVED")}
                      disabled={decidingId === a.id}
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      <Check className="h-4 w-4" />
                      Approve &amp; Execute SAP Write
                    </button>
                    <button
                      onClick={() => handleDecision(a, "REJECTED")}
                      disabled={decidingId === a.id}
                      className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                    >
                      <X className="h-4 w-4" />
                      Reject
                    </button>
                  </div>
                ) : (
                  <p className="text-xs text-amber-600">
                    Manager or Admin role is required to approve or reject this transaction.
                  </p>
                )
              ) : (
                <p className="text-xs text-slate-500">
                  Reviewed by: <b>{a.reviewed_by_email}</b> | Reason: {a.decision_reason || "-"}
                </p>
              )}
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
