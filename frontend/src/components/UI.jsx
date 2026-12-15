import { AlertCircle, Loader2 } from "lucide-react";

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({ title, subtitle, action, children, className = "" }) {
  return (
    <div className={`enterprise-card p-5 ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            {title && (
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">{title}</h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>
            )}
          </div>
          {action}
        </div>
      )}
      {children}
    </div>
  );
}

export function StatCard({ label, value, sublabel, icon: Icon, tone = "blue" }) {
  const toneStyles = {
    blue: "bg-blue-50 text-blue-600 dark:bg-blue-950/60 dark:text-blue-400",
    emerald: "bg-emerald-50 text-emerald-600 dark:bg-emerald-950/60 dark:text-emerald-400",
    amber: "bg-amber-50 text-amber-600 dark:bg-amber-950/60 dark:text-amber-400",
    rose: "bg-rose-50 text-rose-600 dark:bg-rose-950/60 dark:text-rose-400",
    violet: "bg-violet-50 text-violet-600 dark:bg-violet-950/60 dark:text-violet-400",
  };
  return (
    <div className="enterprise-card flex items-start justify-between p-4">
      <div>
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
          {label}
        </p>
        <p className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">{value}</p>
        {sublabel && (
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sublabel}</p>
        )}
      </div>
      {Icon && (
        <div className={`rounded-lg p-2.5 ${toneStyles[tone] || toneStyles.blue}`}>
          <Icon className="h-5 w-5" />
        </div>
      )}
    </div>
  );
}

export function StatusBadge({ value }) {
  const v = String(value || "").toUpperCase();
  let cls = "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300";
  if (
    ["SUCCESS", "APPROVED", "COMPLETED", "OPERATIONAL", "HEALTHY", "INDEXED", "RELEASED", "DELIVERED", "PAID", "LOW", "TRUE"].includes(v)
  ) {
    cls = "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300";
  } else if (
    ["PENDING", "PENDING_APPROVAL", "AWAITING_APPROVAL", "IN_PROGRESS", "MEDIUM", "WARNING", "DELAYED", "DEGRADED", "PARTIAL", "OPEN"].includes(v)
  ) {
    cls = "bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300";
  } else if (
    ["FAILED", "REJECTED", "CRITICAL", "HIGH", "DOWN", "EMERGENCY", "OVERDUE", "DENIED"].includes(v)
  ) {
    cls = "bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300";
  } else if (["ADMIN", "MANAGER", "INFO"].includes(v)) {
    cls = "bg-blue-100 text-blue-800 dark:bg-blue-950/70 dark:text-blue-300";
  }
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {String(value)}
    </span>
  );
}

export function LoadingState({ message = "Loading enterprise data..." }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500 dark:text-slate-400">
      <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorAlert({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/60 dark:bg-rose-950/50 dark:text-rose-300">
      <div className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button onClick={onRetry} className="text-xs font-semibold underline">
          Retry
        </button>
      )}
    </div>
  );
}
