import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Lock, Mail, ShieldCheck, UserPlus } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { extractErrorMessage } from "../services/api";
import { ErrorAlert } from "../components/UI";

export default function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [fullName, setFullName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register({
          email,
          full_name: fullName,
          job_title: jobTitle,
          password,
          password_confirm: passwordConfirm,
        });
      }
      navigate("/");
    } catch (err) {
      setError(extractErrorMessage(err, "Authentication failed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-lg font-bold text-white">
            EX
          </div>
          <div>
            <h1 className="text-xl font-bold text-white">EnterpriseX AI</h1>
            <p className="text-xs text-slate-400">
              Intelligent Enterprise Automation &amp; AI Platform
            </p>
          </div>
        </div>

        <div className="mb-6 grid grid-cols-2 rounded-lg bg-slate-950 p-1">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError("");
            }}
            className={`rounded-md py-2 text-xs font-semibold transition ${
              mode === "login" ? "bg-blue-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError("");
            }}
            className={`rounded-md py-2 text-xs font-semibold transition ${
              mode === "register" ? "bg-blue-600 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Register Employee
          </button>
        </div>

        <ErrorAlert message={error} />

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Jane Doe"
                  className="enterprise-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Job Title</label>
                <input
                  type="text"
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                  placeholder="Reliability Engineer"
                  className="enterprise-input"
                />
              </div>
            </>
          )}

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Email</label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@enterprisex.local"
                className="enterprise-input pl-10"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="enterprise-input pl-10"
              />
            </div>
          </div>

          {mode === "register" && (
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Confirm Password
              </label>
              <input
                type="password"
                required
                value={passwordConfirm}
                onChange={(e) => setPasswordConfirm(e.target.value)}
                placeholder="••••••••"
                className="enterprise-input"
              />
            </div>
          )}

          <button type="submit" disabled={loading} className="enterprise-btn-primary w-full py-2.5">
            {mode === "login" ? (
              <>
                <ShieldCheck className="h-4 w-4" />
                {loading ? "Authenticating..." : "Sign In with JWT"}
              </>
            ) : (
              <>
                <UserPlus className="h-4 w-4" />
                {loading ? "Creating Account..." : "Create Employee Account"}
              </>
            )}
          </button>
        </form>

        <div className="mt-6 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-400">
          <p className="font-semibold text-slate-300">Local Bootstrap Accounts</p>
          <p className="mt-1">Admin: admin@enterprisex.local</p>
          <p>Manager: manager@enterprisex.local</p>
          <p>Employee: engineer@enterprisex.local</p>
        </div>
      </div>
    </div>
  );
}
