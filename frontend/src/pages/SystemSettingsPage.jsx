import { useEffect, useState } from "react";
import { Cpu, RefreshCw, Save } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import {
  analyticsApi,
  authApi,
  enterpriseApi,
  extractErrorMessage,
  sapApi,
  unwrapList,
} from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function SystemSettingsPage() {
  const { user, refreshUser, isAdmin, isManagerOrAdmin } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [jobTitle, setJobTitle] = useState(user?.job_title || "");
  const [plants, setPlants] = useState([]);
  const [models, setModels] = useState([]);
  const [sapConns, setSapConns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const loadAll = async () => {
    setLoading(true);
    setError("");
    try {
      const [pRes, mRes] = await Promise.all([
        enterpriseApi.plants(),
        analyticsApi.models(),
      ]);
      setPlants(unwrapList(pRes.data));
      setModels(unwrapList(mRes.data));
      if (isAdmin) {
        const cRes = await sapApi.connections();
        setSapConns(unwrapList(cRes.data));
      }
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load settings"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [isAdmin]);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setError("");
    setMsg("");
    try {
      await authApi.updateMe({ full_name: fullName, job_title: jobTitle });
      await refreshUser();
      setMsg("Profile updated.");
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update profile"));
    }
  };

  const handleTrainForecastModels = async () => {
    setError("");
    setMsg("");
    try {
      const res = await analyticsApi.trainModels();
      setMsg(
        `Trained XGBoost (R²=${res.data.inventory_forecaster.metrics.r2}) & Production Forecaster (R²=${res.data.production_forecaster.metrics.r2})`
      );
      await loadAll();
    } catch (err) {
      setError(extractErrorMessage(err, "Model training failed"));
    }
  };

  const handleTestSap = async (id) => {
    try {
      const res = await sapApi.testConnection(id);
      setMsg(res.data.detail);
    } catch (err) {
      setError(extractErrorMessage(err, "SAP connection test failed"));
    }
  };

  if (loading) return <LoadingState message="Loading system settings & ML model registry..." />;

  return (
    <div>
      <PageHeader
        title="System Settings & Model Registry"
        subtitle="Profile preferences, enterprise plant hierarchy, SAP connectors, and trained ML model metrics"
        actions={
          <button onClick={loadAll} className="enterprise-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Refresh
          </button>
        }
      />
      <ErrorAlert message={error} onRetry={loadAll} />
      {msg && (
        <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300">
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="My Profile">
          <form onSubmit={handleSaveProfile} className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Full Name</label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="enterprise-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Job Title</label>
              <input
                type="text"
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                className="enterprise-input"
              />
            </div>
            <button type="submit" className="enterprise-btn-primary">
              <Save className="h-4 w-4" />
              Save Profile
            </button>
          </form>
        </Card>

        <Card title="Enterprise Plants">
          <div className="space-y-2 text-xs">
            {plants.map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800"
              >
                <div>
                  <p className="font-semibold">
                    {p.code} – {p.name}
                  </p>
                  <p className="text-slate-500">
                    SAP Plant: {p.sap_plant_code} | {p.location}
                  </p>
                </div>
                <StatusBadge value={p.is_active ? "SUCCESS" : "DENIED"} />
              </div>
            ))}
          </div>
        </Card>
      </div>

      {isAdmin && sapConns.length > 0 && (
        <Card title="SAP S/4HANA Connection Configurations" className="mt-6">
          <div className="space-y-2 text-xs">
            {sapConns.map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between rounded-lg border border-slate-200 p-3 dark:border-slate-800"
              >
                <div>
                  <p className="font-semibold">
                    {c.name} ({c.system_id})
                  </p>
                  <p className="font-mono text-slate-500">{c.base_url}</p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge value={c.mode} />
                  <button
                    onClick={() => handleTestSap(c.id)}
                    className="enterprise-btn-secondary py-1 text-xs"
                  >
                    Test Connection
                  </button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      <Card
        title="Trained ML Model Registry & Evaluation Metrics"
        className="mt-6"
        action={
          isManagerOrAdmin && (
            <button onClick={handleTrainForecastModels} className="enterprise-btn-primary">
              <Cpu className="h-4 w-4" />
              Retrain Forecasting Models
            </button>
          )
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">Model</th>
                <th className="py-2 pr-3">Algorithm</th>
                <th className="py-2 pr-3">Version</th>
                <th className="py-2 pr-3">Train / Test</th>
                <th className="py-2">Test Metrics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {models.map((m) => (
                <tr key={m.id}>
                  <td className="py-2.5 pr-3 font-mono font-semibold">{m.model_name}</td>
                  <td className="py-2.5 pr-3">{m.algorithm}</td>
                  <td className="py-2.5 pr-3">v{m.version}</td>
                  <td className="py-2.5 pr-3">
                    {m.train_samples} / {m.test_samples}
                  </td>
                  <td className="py-2.5 font-mono">{JSON.stringify(m.metrics)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
