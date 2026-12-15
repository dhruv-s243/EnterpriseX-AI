import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("ex_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let isRefreshing = false;
let refreshQueue = [];

const flushQueue = (error, token = null) => {
  refreshQueue.forEach((p) => (error ? p.reject(error) : p.resolve(token)));
  refreshQueue = [];
};

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry && !original.url?.includes("/auth/")) {
      const refreshToken = localStorage.getItem("ex_refresh_token");
      if (!refreshToken) {
        localStorage.removeItem("ex_access_token");
        localStorage.removeItem("ex_user");
        return Promise.reject(error);
      }

      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          refreshQueue.push({ resolve, reject });
        }).then((newToken) => {
          original.headers.Authorization = `Bearer ${newToken}`;
          return apiClient(original);
        });
      }

      original._retry = true;
      isRefreshing = true;
      try {
        const res = await axios.post(`${API_BASE_URL}/auth/refresh/`, { refresh: refreshToken });
        const newAccess = res.data.access;
        localStorage.setItem("ex_access_token", newAccess);
        if (res.data.refresh) {
          localStorage.setItem("ex_refresh_token", res.data.refresh);
        }
        flushQueue(null, newAccess);
        original.headers.Authorization = `Bearer ${newAccess}`;
        return apiClient(original);
      } catch (refreshErr) {
        flushQueue(refreshErr, null);
        localStorage.removeItem("ex_access_token");
        localStorage.removeItem("ex_refresh_token");
        localStorage.removeItem("ex_user");
        return Promise.reject(refreshErr);
      } finally {
        isRefreshing = false;
      }
    }
    return Promise.reject(error);
  }
);

export function extractErrorMessage(err, fallback = "Request failed") {
  const data = err?.response?.data;
  if (!data) return err?.message || fallback;
  if (typeof data.detail === "string") return data.detail;
  if (typeof data === "string") return data;
  const entries = Object.entries(data);
  if (entries.length > 0) {
    const [k, v] = entries[0];
    return `${k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`;
  }
  return fallback;
}

export const unwrapList = (data) => (Array.isArray(data) ? data : data?.results || []);

export const authApi = {
  login: (payload) => apiClient.post("/auth/login/", payload),
  register: (payload) => apiClient.post("/auth/register/", payload),
  logout: (refresh) => apiClient.post("/auth/logout/", { refresh }),
  me: () => apiClient.get("/auth/me/"),
  updateMe: (payload) => apiClient.patch("/auth/me/", payload),
  changePassword: (payload) => apiClient.post("/auth/change-password/", payload),
  roles: () => apiClient.get("/auth/roles/"),
  users: (params) => apiClient.get("/accounts/users/", { params }),
  createUser: (payload) => apiClient.post("/accounts/users/", payload),
  updateUser: (id, payload) => apiClient.patch(`/accounts/users/${id}/`, payload),
  activateUser: (id) => apiClient.post(`/accounts/users/${id}/activate/`),
  deactivateUser: (id) => apiClient.post(`/accounts/users/${id}/deactivate/`),
};

export const enterpriseApi = {
  companies: () => apiClient.get("/enterprise/companies/"),
  plants: () => apiClient.get("/enterprise/plants/"),
  departments: () => apiClient.get("/enterprise/departments/"),
  configs: () => apiClient.get("/enterprise/configs/"),
  updateConfig: (id, payload) => apiClient.patch(`/enterprise/configs/${id}/`, payload),
};

export const sapApi = {
  connections: () => apiClient.get("/sap/connections/"),
  testConnection: (id) => apiClient.post(`/sap/connections/${id}/test/`),
  materials: (params) => apiClient.get("/sap/mm/materials/", { params }),
  inventory: (params) => apiClient.get("/sap/mm/inventory/", { params }),
  lowStock: () => apiClient.get("/sap/mm/inventory/low-stock/"),
  vendors: () => apiClient.get("/sap/mm/vendors/"),
  purchaseRequisitions: () => apiClient.get("/sap/mm/purchase-requisitions/"),
  approvePR: (id) => apiClient.post(`/sap/mm/purchase-requisitions/${id}/approve/`),
  purchaseOrders: () => apiClient.get("/sap/mm/purchase-orders/"),
  productionOrders: (params) => apiClient.get("/sap/pp/production-orders/", { params }),
  equipment: () => apiClient.get("/sap/pm/equipment/"),
  maintenanceHistory: () => apiClient.get("/sap/pm/maintenance-history/"),
  breakdowns: () => apiClient.get("/sap/pm/breakdowns/"),
  notifications: () => apiClient.get("/sap/pm/notifications/"),
  workOrders: () => apiClient.get("/sap/pm/work-orders/"),
  draftWorkOrder: (payload) => apiClient.post("/sap/pm/work-orders/draft/", payload),
  invoices: () => apiClient.get("/sap/fi/invoices/"),
  expenses: () => apiClient.get("/sap/fi/expenses/"),
  salesOrders: () => apiClient.get("/sap/sd/sales-orders/"),
  odataQuery: (entitySet, params) => apiClient.get(`/sap/odata/${entitySet}/`, { params }),
};

export const knowledgeApi = {
  documents: (params) => apiClient.get("/knowledge/documents/", { params }),
  uploadDocument: (formData) =>
    apiClient.post("/knowledge/documents/", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  deleteDocument: (id) => apiClient.delete(`/knowledge/documents/${id}/`),
  documentVersions: (id) => apiClient.get(`/knowledge/documents/${id}/versions/`),
  search: (payload) => apiClient.post("/knowledge/search/", payload),
  evaluate: (payload) => apiClient.post("/knowledge/evaluate/", payload),
};

export const agentsApi = {
  registry: () => apiClient.get("/agents/registry/"),
  updateAgent: (id, payload) => apiClient.patch(`/agents/registry/${id}/`, payload),
  tools: () => apiClient.get("/agents/tools/"),
  conversations: () => apiClient.get("/agents/conversations/"),
  executions: () => apiClient.get("/agents/executions/"),
  executeCopilot: (payload) => apiClient.post("/agents/copilot/execute/", payload),
};

export const analyticsApi = {
  kpis: (params) => apiClient.get("/analytics/kpis/", { params }),
  production: (params) => apiClient.get("/analytics/production/", { params }),
  inventory: (params) => apiClient.get("/analytics/inventory/", { params }),
  models: () => apiClient.get("/analytics/models/"),
  trainModels: () => apiClient.post("/analytics/models/train/"),
  forecastInventory: (payload) => apiClient.post("/analytics/forecast/inventory/", payload),
  forecastProduction: (payload) => apiClient.post("/analytics/forecast/production/", payload),
};

export const maintenanceApi = {
  health: () => apiClient.get("/maintenance/health/"),
  telemetry: () => apiClient.get("/maintenance/telemetry/"),
  ingestTelemetry: (payload) => apiClient.post("/maintenance/telemetry/", payload),
  alerts: () => apiClient.get("/maintenance/alerts/"),
  acknowledgeAlert: (id) => apiClient.post(`/maintenance/alerts/${id}/acknowledge/`),
  resolveAlert: (id) => apiClient.post(`/maintenance/alerts/${id}/resolve/`),
  trainModels: () => apiClient.post("/maintenance/models/train/"),
  predict: (payload) => apiClient.post("/maintenance/predict/", payload),
};

export const automationApi = {
  workflows: () => apiClient.get("/automation/workflows/"),
  updateWorkflow: (id, payload) => apiClient.patch(`/automation/workflows/${id}/`, payload),
  triggerWorkflow: (id, payload) => apiClient.post(`/automation/workflows/${id}/trigger/`, payload),
  executions: () => apiClient.get("/automation/executions/"),
  approvals: (params) => apiClient.get("/automation/approvals/", { params }),
  decideApproval: (id, payload) => apiClient.post(`/automation/approvals/${id}/decide/`, payload),
  notifications: () => apiClient.get("/automation/notifications/"),
  markRead: (id) => apiClient.post(`/automation/notifications/${id}/read/`),
  reports: () => apiClient.get("/automation/reports/"),
  downloadReportBlob: (id) =>
    apiClient.get(`/automation/reports/${id}/download/`, { responseType: "blob" }),
};

export const auditApi = {
  activities: () => apiClient.get("/audit/activities/"),
  sapTransactions: () => apiClient.get("/audit/sap-transactions/"),
  agentExecutions: () => apiClient.get("/audit/agent-executions/"),
  approvals: () => apiClient.get("/audit/approvals/"),
  automations: () => apiClient.get("/audit/automations/"),
};
