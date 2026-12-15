import { useEffect, useState } from "react";
import { TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../hooks/useAuth";
import { analyticsApi, extractErrorMessage, sapApi, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function InventoryManagementPage() {
  const { isManagerOrAdmin } = useAuth();
  const [inv, setInv] = useState(null);
  const [prs, setPrs] = useState([]);
  const [materialNumber, setMaterialNumber] = useState("MAT-SP-901");
  const [horizonDays, setHorizonDays] = useState(7);
  const [forecast, setForecast] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const [invRes, prRes] = await Promise.all([
        analyticsApi.inventory(),
        sapApi.purchaseRequisitions(),
      ]);
      setInv(invRes.data);
      setPrs(unwrapList(prRes.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load inventory data"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleForecast = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const res = await analyticsApi.forecastInventory({
        material_number: materialNumber,
        horizon_days: Number(horizonDays),
      });
      setForecast(res.data);
    } catch (err) {
      setError(extractErrorMessage(err, "XGBoost demand forecast failed"));
    }
  };

  const handleApprovePR = async (id) => {
    try {
      await sapApi.approvePR(id);
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "PR approval failed"));
    }
  };

  if (loading) return <LoadingState message="Loading SAP MM inventory & XGBoost forecasting..." />;

  return (
    <div>
      <PageHeader
        title="Inventory Management & XGBoost Demand Forecasting"
        subtitle="SAP MM stock vs. reorder thresholds, purchase requisitions, and ML demand prediction"
      />
      <ErrorAlert message={error} onRetry={loadData} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Stock Levels vs. Reorder Point">
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={inv?.materials || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="material_number" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="unrestricted_qty" name="On Hand" fill="#2563eb" />
                <Bar dataKey="reorder_point" name="Reorder Point" fill="#f59e0b" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="XGBoost Demand Forecast">
          <form onSubmit={handleForecast} className="mb-4 flex flex-wrap gap-2">
            <select
              value={materialNumber}
              onChange={(e) => setMaterialNumber(e.target.value)}
              className="enterprise-input w-44"
            >
              {(inv?.materials || []).map((m) => (
                <option key={m.material_number} value={m.material_number}>
                  {m.material_number}
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              max={30}
              value={horizonDays}
              onChange={(e) => setHorizonDays(e.target.value)}
              className="enterprise-input w-24"
            />
            <button type="submit" className="enterprise-btn-primary">
              <TrendingUp className="h-4 w-4" />
              Predict
            </button>
          </form>

          {forecast ? (
            <div>
              <p className="mb-2 text-xs text-slate-500">
                Total {forecast.horizon_days}-Day Demand: <b>{forecast.total_predicted_demand}</b>{" "}
                | XGBoost Test R²: {forecast.evaluation_metrics?.r2}
              </p>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={forecast.forecasts}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="predicted_demand"
                      name="Predicted Demand"
                      stroke="#10b981"
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          ) : (
            <p className="py-12 text-center text-sm text-slate-400">
              Select a material and click Predict to run XGBoost demand forecasting.
            </p>
          )}
        </Card>
      </div>

      <Card title="Material Stock & Purchase Requisitions" className="mt-6">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">PR #</th>
                <th className="py-2 pr-3">Material</th>
                <th className="py-2 pr-3">Qty</th>
                <th className="py-2 pr-3">Required Date</th>
                <th className="py-2 pr-3">Status</th>
                {isManagerOrAdmin && <th className="py-2">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {prs.map((pr) => (
                <tr key={pr.id}>
                  <td className="py-2.5 pr-3 font-mono font-semibold">{pr.pr_number}</td>
                  <td className="py-2.5 pr-3">{pr.material_number}</td>
                  <td className="py-2.5 pr-3">{pr.quantity}</td>
                  <td className="py-2.5 pr-3">{pr.required_date}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={pr.status} />
                  </td>
                  {isManagerOrAdmin && (
                    <td className="py-2.5">
                      {(pr.status === "OPEN" || pr.status === "PENDING_APPROVAL") && (
                        <button
                          onClick={() => handleApprovePR(pr.id)}
                          className="text-xs font-semibold text-blue-600 hover:underline"
                        >
                          Approve PR
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
