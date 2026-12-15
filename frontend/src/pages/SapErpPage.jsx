import { useEffect, useState } from "react";
import { Play, PlusCircle, RefreshCw } from "lucide-react";
import { extractErrorMessage, sapApi, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

const TABS = [
  { id: "pp", label: "SAP PP (Production)" },
  { id: "pm", label: "SAP PM (Maintenance)" },
  { id: "mm", label: "SAP MM (Procurement)" },
  { id: "fi", label: "SAP FI (Finance)" },
  { id: "sd", label: "SAP SD (Sales)" },
  { id: "odata", label: "OData v2 Simulator" },
];

export default function SapErpPage() {
  const [tab, setTab] = useState("pp");
  const [data, setData] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [odataSet, setOdataSet] = useState("ProductionOrderSet");
  const [odataFilter, setOdataFilter] = useState("status eq 'DELAYED'");
  const [odataResult, setOdataResult] = useState(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftEq, setDraftEq] = useState("EQ-PRESS-02");
  const [draftMsg, setDraftMsg] = useState("");

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [pp, eq, bd, wo, po, inv, so] = await Promise.all([
        sapApi.productionOrders(),
        sapApi.equipment(),
        sapApi.breakdowns(),
        sapApi.workOrders(),
        sapApi.purchaseOrders(),
        sapApi.invoices(),
        sapApi.salesOrders(),
      ]);
      setData({
        productionOrders: unwrapList(pp.data),
        equipment: unwrapList(eq.data),
        breakdowns: unwrapList(bd.data),
        workOrders: unwrapList(wo.data),
        purchaseOrders: unwrapList(po.data),
        invoices: unwrapList(inv.data),
        salesOrders: unwrapList(so.data),
      });
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load SAP ERP records"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const runOdata = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const params = { $top: 10 };
      if (odataFilter.trim()) params.$filter = odataFilter.trim();
      const res = await sapApi.odataQuery(odataSet, params);
      setOdataResult(res.data);
    } catch (err) {
      setError(extractErrorMessage(err, "OData query failed"));
    }
  };

  const submitDraftWO = async (e) => {
    e.preventDefault();
    setDraftMsg("");
    setError("");
    try {
      const res = await sapApi.draftWorkOrder({
        equipment_id: draftEq,
        title: draftTitle,
        description: "Drafted manually from SAP ERP Management console.",
        priority: "HIGH",
      });
      setDraftMsg(`Created Work Order Draft: ${res.data.work_order_number} (${res.data.status})`);
      setDraftTitle("");
      await loadAll();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to draft work order"));
    }
  };

  if (loading) return <LoadingState message="Querying simulated SAP S/4HANA modules..." />;

  return (
    <div>
      <PageHeader
        title="SAP ERP Management (Simulated S/4HANA)"
        subtitle="Decoupled SAP MM, PP, PM, FI, SD modules and OData v2 API endpoints"
        actions={
          <button onClick={loadAll} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />

      <ErrorAlert message={error} onRetry={loadAll} />

      <div className="mb-5 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              tab === t.id
                ? "bg-blue-600 text-white"
                : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "pp" && (
        <Card title="SAP PP – Production Orders">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Order</th>
                  <th className="py-2 pr-3">Material</th>
                  <th className="py-2 pr-3">Equipment</th>
                  <th className="py-2 pr-3">Planned / Actual</th>
                  <th className="py-2 pr-3">Efficiency</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {(data.productionOrders || []).map((o) => (
                  <tr key={o.id}>
                    <td className="py-2 pr-3 font-mono text-xs font-semibold">{o.order_number}</td>
                    <td className="py-2 pr-3">{o.material_number}</td>
                    <td className="py-2 pr-3">{o.equipment_code || "-"}</td>
                    <td className="py-2 pr-3">
                      {o.planned_qty} / {o.actual_qty}
                    </td>
                    <td className="py-2 pr-3">{o.efficiency_pct}%</td>
                    <td className="py-2">
                      <StatusBadge value={o.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "pm" && (
        <div className="space-y-6">
          <Card title="Draft SAP PM Work Order (Requires Approval to Release)">
            {draftMsg && (
              <p className="mb-3 rounded bg-emerald-50 p-2 text-xs text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
                {draftMsg}
              </p>
            )}
            <form onSubmit={submitDraftWO} className="flex flex-col gap-3 sm:flex-row">
              <select
                value={draftEq}
                onChange={(e) => setDraftEq(e.target.value)}
                className="enterprise-input sm:w-56"
              >
                {(data.equipment || []).map((eq) => (
                  <option key={eq.id} value={eq.equipment_id}>
                    {eq.equipment_id} – {eq.name}
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                value={draftTitle}
                onChange={(e) => setDraftTitle(e.target.value)}
                placeholder="Work order title..."
                className="enterprise-input flex-1"
              />
              <button type="submit" className="enterprise-btn-primary">
                <PlusCircle className="h-4 w-4" />
                Create Draft
              </button>
            </form>
          </Card>

          <Card title="SAP PM – Work Orders & Breakdowns">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                    <th className="py-2 pr-3">WO #</th>
                    <th className="py-2 pr-3">Equipment</th>
                    <th className="py-2 pr-3">Title</th>
                    <th className="py-2 pr-3">Priority</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Sync State</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {(data.workOrders || []).map((w) => (
                    <tr key={w.id}>
                      <td className="py-2 pr-3 font-mono text-xs font-semibold">
                        {w.work_order_number}
                      </td>
                      <td className="py-2 pr-3">{w.equipment_code}</td>
                      <td className="py-2 pr-3">{w.title}</td>
                      <td className="py-2 pr-3">
                        <StatusBadge value={w.priority} />
                      </td>
                      <td className="py-2 pr-3">
                        <StatusBadge value={w.status} />
                      </td>
                      <td className="py-2 text-xs text-slate-500">{w.sap_sync_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {tab === "mm" && (
        <Card title="SAP MM – Purchase Orders">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">PO #</th>
                  <th className="py-2 pr-3">Vendor</th>
                  <th className="py-2 pr-3">Material</th>
                  <th className="py-2 pr-3">Qty / Amount</th>
                  <th className="py-2 pr-3">Expected Delivery</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {(data.purchaseOrders || []).map((po) => (
                  <tr key={po.id}>
                    <td className="py-2 pr-3 font-mono text-xs font-semibold">{po.po_number}</td>
                    <td className="py-2 pr-3">{po.vendor_name}</td>
                    <td className="py-2 pr-3">{po.material_number}</td>
                    <td className="py-2 pr-3">
                      {po.quantity} (${po.net_amount})
                    </td>
                    <td className="py-2 pr-3">{po.expected_delivery_date}</td>
                    <td className="py-2">
                      <StatusBadge value={po.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "fi" && (
        <Card title="SAP FI – Vendor Invoices">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Invoice #</th>
                  <th className="py-2 pr-3">Vendor</th>
                  <th className="py-2 pr-3">Amount</th>
                  <th className="py-2 pr-3">Due Date</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {(data.invoices || []).map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-2 pr-3 font-mono text-xs font-semibold">
                      {inv.invoice_number}
                    </td>
                    <td className="py-2 pr-3">{inv.vendor_name || "-"}</td>
                    <td className="py-2 pr-3">
                      {inv.currency} {inv.amount}
                    </td>
                    <td className="py-2 pr-3">{inv.due_date}</td>
                    <td className="py-2">
                      <StatusBadge value={inv.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "sd" && (
        <Card title="SAP SD – Sales Orders">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">SO #</th>
                  <th className="py-2 pr-3">Customer</th>
                  <th className="py-2 pr-3">Material</th>
                  <th className="py-2 pr-3">Value</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {(data.salesOrders || []).map((so) => (
                  <tr key={so.id}>
                    <td className="py-2 pr-3 font-mono text-xs font-semibold">{so.so_number}</td>
                    <td className="py-2 pr-3">{so.customer_name}</td>
                    <td className="py-2 pr-3">{so.material_number}</td>
                    <td className="py-2 pr-3">
                      {so.currency} {so.net_value}
                    </td>
                    <td className="py-2">
                      <StatusBadge value={so.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === "odata" && (
        <Card title="Simulated SAP S/4HANA OData v2 Query Runner">
          <form onSubmit={runOdata} className="mb-4 flex flex-col gap-3 sm:flex-row">
            <select
              value={odataSet}
              onChange={(e) => setOdataSet(e.target.value)}
              className="enterprise-input sm:w-56"
            >
              <option value="ProductionOrderSet">ProductionOrderSet</option>
              <option value="EquipmentSet">EquipmentSet</option>
              <option value="BreakdownRecordSet">BreakdownRecordSet</option>
              <option value="WorkOrderSet">WorkOrderSet</option>
              <option value="InventoryStockSet">InventoryStockSet</option>
              <option value="SalesOrderSet">SalesOrderSet</option>
            </select>
            <input
              type="text"
              value={odataFilter}
              onChange={(e) => setOdataFilter(e.target.value)}
              placeholder="$filter expression (e.g. status eq 'DELAYED')"
              className="enterprise-input flex-1 font-mono text-xs"
            />
            <button type="submit" className="enterprise-btn-primary">
              <Play className="h-4 w-4" />
              Execute OData
            </button>
          </form>
          {odataResult && (
            <pre className="max-h-96 overflow-auto rounded-lg bg-slate-950 p-4 font-mono text-xs text-emerald-300">
              {JSON.stringify(odataResult, null, 2)}
            </pre>
          )}
        </Card>
      )}
    </div>
  );
}
