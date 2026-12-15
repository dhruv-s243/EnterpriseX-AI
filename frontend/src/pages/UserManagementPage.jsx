import { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { authApi, extractErrorMessage, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function UserManagementPage() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    email: "",
    full_name: "",
    job_title: "",
    role: "EMPLOYEE",
    password: "",
  });

  const loadUsers = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await authApi.users();
      setUsers(unwrapList(res.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load users (Admin role required)"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadUsers();
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await authApi.createUser(form);
      setForm({ email: "", full_name: "", job_title: "", role: "EMPLOYEE", password: "" });
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to create user"));
    }
  };

  const toggleActive = async (u) => {
    setError("");
    try {
      if (u.is_active) {
        await authApi.deactivateUser(u.id);
      } else {
        await authApi.activateUser(u.id);
      }
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update user status"));
    }
  };

  const changeRole = async (u, role) => {
    setError("");
    try {
      await authApi.updateUser(u.id, { role });
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to update role"));
    }
  };

  if (loading) return <LoadingState message="Loading enterprise user accounts..." />;

  return (
    <div>
      <PageHeader
        title="User & RBAC Management"
        subtitle="Provision Admin, Manager, and Employee accounts with role-based permissions"
      />
      <ErrorAlert message={error} onRetry={loadUsers} />

      <Card title="Provision New User" className="mb-6">
        <form onSubmit={handleCreate} className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          <input
            type="email"
            required
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            placeholder="Email"
            className="enterprise-input"
          />
          <input
            type="text"
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            placeholder="Full Name"
            className="enterprise-input"
          />
          <select
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
            className="enterprise-input"
          >
            <option value="EMPLOYEE">Employee</option>
            <option value="MANAGER">Manager</option>
            <option value="ADMIN">Admin</option>
          </select>
          <input
            type="password"
            required
            minLength={8}
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            placeholder="Initial Password"
            className="enterprise-input"
          />
          <button type="submit" className="enterprise-btn-primary">
            <UserPlus className="h-4 w-4" />
            Create User
          </button>
        </form>
      </Card>

      <Card title={`Enterprise Users (${users.length})`}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="py-2.5 pr-3 font-medium">{u.full_name}</td>
                  <td className="py-2.5 pr-3 text-xs">{u.email}</td>
                  <td className="py-2.5 pr-3">
                    <select
                      value={u.role}
                      onChange={(e) => changeRole(u, e.target.value)}
                      className="rounded border border-slate-300 bg-transparent px-2 py-1 text-xs dark:border-slate-700"
                    >
                      <option value="EMPLOYEE">EMPLOYEE</option>
                      <option value="MANAGER">MANAGER</option>
                      <option value="ADMIN">ADMIN</option>
                    </select>
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={u.is_active ? "SUCCESS" : "DENIED"} />
                  </td>
                  <td className="py-2.5">
                    <button
                      onClick={() => toggleActive(u)}
                      className="text-xs font-semibold text-blue-600 hover:underline"
                    >
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
