import { useEffect, useState } from "react";
import { Cpu, RefreshCw, Send } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { extractErrorMessage, maintenanceApi, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function PredictiveMaintenancePage() {
  const { isManagerOrAdmin } = useAuth();
  const [machines, setMachines] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState("");
  const [trainMsg, setTrainMsg] = useState("");
  const [form, setForm] = useState({
    equipment_id: "EQ-CNC-01",
    spindle_temp_c: 85,
    vibration_rms: 6.9,
    hydraulic_pressure_bar: 202,
    motor_current_a: 50,
    operating_hours: 11500,
    hours_since_maintenance: 910,
  });

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const [hRes, aRes] = await Promise.all([maintenanceApi.health(), maintenanceApi.alerts()]);
      setMachines(hRes.data.machines || []);
      setAlerts(unwrapList(aRes.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load predictive maintenance data"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleTrain = async () => {
    setTraining(true);
    setError("");
    setTrainMsg("");
    try {
      const res = await maintenanceApi.trainModels();
      setTrainMsg(
        `Trained IsoForest (F1=${res.data.anomaly_detector.metrics.f1}) & PyTorch FailureNet (AUC=${res.data.failure_risk_predictor.metrics.roc_auc})`
      );
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "Training failed"));
    } finally {
      setTraining(false);
    }
  };

  const handleIngest = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await maintenanceApi.ingestTelemetry({
        ...form,
        spindle_temp_c: Number(form.spindle_temp_c),
        vibration_rms: Number(form.vibration_rms),
        hydraulic_pressure_bar: Number(form.hydraulic_pressure_bar),
        motor_current_a: Number(form.motor_current_a),
        operating_hours: Number(form.operating_hours),
        hours_since_maintenance: Number(form.hours_since_maintenance),
      });
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to ingest telemetry"));
    }
  };

  const handleAck = async (id) => {
    try {
      await maintenanceApi.acknowledgeAlert(id);
      await loadData();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to acknowledge alert"));
    }
  };

  if (loading) return <LoadingState message="Evaluating machine health & ML models..." />;

  return (
    <div>
      <PageHeader
        title="Predictive Maintenance (Isolation Forest & PyTorch)"
        subtitle="Real-time sensor anomaly scoring, failure risk probability, RUL estimation, and explainable risk factors"
        actions={
          <div className="flex gap-2">
            {isManagerOrAdmin && (
              <button onClick={handleTrain} disabled={training} className="enterprise-btn-primary">
                <Cpu className="h-4 w-4" />
                {training ? "Training..." : "Train ML Models"}
              </button>
            )}
            <button onClick={loadData} className="enterprise-btn-secondary">
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
          </div>
        }
      />
      <ErrorAlert message={error} onRetry={loadData} />
      {trainMsg && (
        <div className="mb-4 rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300">
          {trainMsg}
        </div>
      )}

      <div className="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {machines.map((m) => (
          <Card
            key={m.equipment_id}
            title={`${m.equipment_id} – ${m.name}`}
            action={<StatusBadge value={m.risk_level} />}
          >
            <div className="space-y-1.5 text-xs">
              <p>
                Health Score: <span className="font-bold">{m.health_score}%</span> | RUL:{" "}
                <span className="font-semibold">{m.estimated_rul_hours} hrs</span>
              </p>
              <p>
                PyTorch Failure Prob:{" "}
                <span className="font-semibold">{(m.failure_probability * 100).toFixed(1)}%</span> |
                Anomaly: <StatusBadge value={m.is_anomaly ? "CRITICAL" : "HEALTHY"} />
              </p>
              <div className="mt-2 rounded bg-slate-50 p-2 dark:bg-slate-950">
                <p className="font-semibold text-slate-600 dark:text-slate-300">
                  Top Deviating Features:
                </p>
                {(m.top_feature_deviations || []).map((d) => (
                  <p key={d.feature} className="text-slate-500">
                    {d.feature}: {d.value} (z={d.z_score})
                  </p>
                ))}
              </div>
            </div>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Ingest Sensor Telemetry Reading">
          <form onSubmit={handleIngest} className="grid grid-cols-2 gap-3 text-xs">
            <div className="col-span-2">
              <label className="mb-1 block font-medium">Equipment</label>
              <select
                value={form.equipment_id}
                onChange={(e) => setForm({ ...form, equipment_id: e.target.value })}
                className="enterprise-input"
              >
                {machines.map((m) => (
                  <option key={m.equipment_id} value={m.equipment_id}>
                    {m.equipment_id} – {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-medium">Spindle Temp (°C)</label>
              <input
                type="number"
                step="0.1"
                value={form.spindle_temp_c}
                onChange={(e) => setForm({ ...form, spindle_temp_c: e.target.value })}
                className="enterprise-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium">Vibration RMS (mm/s)</label>
              <input
                type="number"
                step="0.1"
                value={form.vibration_rms}
                onChange={(e) => setForm({ ...form, vibration_rms: e.target.value })}
                className="enterprise-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium">Hydraulic Pressure (bar)</label>
              <input
                type="number"
                step="0.1"
                value={form.hydraulic_pressure_bar}
                onChange={(e) => setForm({ ...form, hydraulic_pressure_bar: e.target.value })}
                className="enterprise-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium">Motor Current (A)</label>
              <input
                type="number"
                step="0.1"
                value={form.motor_current_a}
                onChange={(e) => setForm({ ...form, motor_current_a: e.target.value })}
                className="enterprise-input"
              />
            </div>
            <button type="submit" className="enterprise-btn-primary col-span-2">
              <Send className="h-4 w-4" />
              Score &amp; Store Telemetry
            </button>
          </form>
        </Card>

        <Card title={`Active Maintenance Alerts (${alerts.length})`}>
          <div className="space-y-3 max-h-80 overflow-y-auto">
            {alerts.map((al) => (
              <div
                key={al.id}
                className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold">
                    {al.equipment_code} – {al.alert_type}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <StatusBadge value={al.severity} />
                    <StatusBadge value={al.status} />
                  </div>
                </div>
                <ul className="mt-1.5 list-disc pl-4 text-slate-500">
                  {(al.recommended_actions || []).map((rec, idx) => (
                    <li key={idx}>{rec}</li>
                  ))}
                </ul>
                {isManagerOrAdmin && al.status === "OPEN" && (
                  <button
                    onClick={() => handleAck(al.id)}
                    className="mt-2 font-semibold text-blue-600 hover:underline"
                  >
                    Acknowledge Alert
                  </button>
                )}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
