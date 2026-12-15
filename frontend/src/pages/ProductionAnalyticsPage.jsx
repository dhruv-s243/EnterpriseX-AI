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
import { analyticsApi, extractErrorMessage } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader } from "../components/UI";

export default function ProductionAnalyticsPage() {
  const [prod, setProd] = useState(null);
  const [workCenter, setWorkCenter] = useState("WC-MACH-01");
  const [horizonDays, setHorizonDays] = useState(7);
  const [forecast, setForecast] = useState(null);
  const [loading, setLoading] = useState(true);
  const [forecasting, setForecasting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    analyticsApi
      .production({ days: 14 })
      .then((res) => setProd(res.data))
      .catch((err) => setError(extractErrorMessage(err, "Failed to load production analytics")))
      .finally(() => setLoading(false));
  }, []);

  const runForecast = async (e) => {
    e.preventDefault();
    setForecasting(true);
    setError("");
    try {
      const res = await analyticsApi.forecastProduction({
        work_center: workCenter,
        horizon_days: Number(horizonDays),
      });
      setForecast(res.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Production forecast failed"));
    } finally {
      setForecasting(false);
    }
  };

  if (loading) return <LoadingState message="Loading production analytics..." />;

  return (
    <div>
      <PageHeader
        title="Production Analytics & Output Forecasting"
        subtitle="Planned vs. actual production losses by work center and ML time-series forecasting"
      />
      <ErrorAlert message={error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Daily Production Output & Losses">
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={prod?.daily_trend || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="actual_qty" name="Actual" fill="#2563eb" />
                <Bar dataKey="loss_qty" name="Loss" fill="#e11d48" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Efficiency by Work Center">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <th className="py-2 pr-3">Work Center</th>
                  <th className="py-2 pr-3">Planned</th>
                  <th className="py-2 pr-3">Actual</th>
                  <th className="py-2 pr-3">Loss</th>
                  <th className="py-2">Efficiency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {(prod?.by_work_center || []).map((w) => (
                  <tr key={w.work_center}>
                    <td className="py-2.5 pr-3 font-mono font-semibold">{w.work_center}</td>
                    <td className="py-2.5 pr-3">{w.planned_qty}</td>
                    <td className="py-2.5 pr-3">{w.actual_qty}</td>
                    <td className="py-2.5 pr-3 text-rose-500">{w.loss_qty}</td>
                    <td className="py-2.5 font-semibold">{w.efficiency_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <Card title="ML Time-Series Production Forecast" className="mt-6">
        <form onSubmit={runForecast} className="mb-4 flex flex-wrap items-center gap-3">
          <select
            value={workCenter}
            onChange={(e) => setWorkCenter(e.target.value)}
            className="enterprise-input w-52"
          >
            <option value="WC-MACH-01">WC-MACH-01 (CNC)</option>
            <option value="WC-PRESS-01">WC-PRESS-01 (Press)</option>
            <option value="WC-ASSY-01">WC-ASSY-01 (Conveyor)</option>
            <option value="WC-WELD-01">WC-WELD-01 (Welder)</option>
          </select>
          <input
            type="number"
            min={1}
            max={30}
            value={horizonDays}
            onChange={(e) => setHorizonDays(e.target.value)}
            className="enterprise-input w-28"
          />
          <button type="submit" disabled={forecasting} className="enterprise-btn-primary">
            <TrendingUp className="h-4 w-4" />
            {forecasting ? "Forecasting..." : "Run Production Forecast"}
          </button>
          {forecast && (
            <span className="text-xs text-slate-500">
              Model v{forecast.model_version} | Test R²: {forecast.evaluation_metrics?.r2} | MAE:{" "}
              {forecast.evaluation_metrics?.mae}
            </span>
          )}
        </form>

        {forecast && (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecast.forecasts}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.25} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="predicted_actual_qty"
                  name="Predicted Output"
                  stroke="#2563eb"
                  strokeWidth={2}
                />
                <Line
                  type="monotone"
                  dataKey="lower_95"
                  name="Lower 95% CI"
                  stroke="#94a3b8"
                  strokeDasharray="4 4"
                />
                <Line
                  type="monotone"
                  dataKey="upper_95"
                  name="Upper 95% CI"
                  stroke="#94a3b8"
                  strokeDasharray="4 4"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>
    </div>
  );
}
