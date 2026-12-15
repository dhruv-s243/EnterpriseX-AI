import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import { LoadingState } from "./components/UI";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import AgentManagementPage from "./pages/AgentManagementPage";
import ApprovalCenterPage from "./pages/ApprovalCenterPage";
import AuditLogsPage from "./pages/AuditLogsPage";
import AutomationWorkflowsPage from "./pages/AutomationWorkflowsPage";
import CopilotPage from "./pages/CopilotPage";
import DocumentManagementPage from "./pages/DocumentManagementPage";
import InventoryManagementPage from "./pages/InventoryManagementPage";
import KnowledgeBasePage from "./pages/KnowledgeBasePage";
import LoginPage from "./pages/LoginPage";
import OverviewDashboardPage from "./pages/OverviewDashboardPage";
import PredictiveMaintenancePage from "./pages/PredictiveMaintenancePage";
import ProductionAnalyticsPage from "./pages/ProductionAnalyticsPage";
import ReportsPage from "./pages/ReportsPage";
import SapErpPage from "./pages/SapErpPage";
import SystemSettingsPage from "./pages/SystemSettingsPage";
import UserManagementPage from "./pages/UserManagementPage";

function ProtectedRoute({ children, allowedRoles }) {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState message="Verifying enterprise session..." />;
  if (!user) return <Navigate to="/login" replace />;
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<OverviewDashboardPage />} />
            <Route path="copilot" element={<CopilotPage />} />
            <Route path="sap" element={<SapErpPage />} />
            <Route path="knowledge" element={<KnowledgeBasePage />} />
            <Route path="documents" element={<DocumentManagementPage />} />
            <Route path="agents" element={<AgentManagementPage />} />
            <Route path="analytics/production" element={<ProductionAnalyticsPage />} />
            <Route path="maintenance" element={<PredictiveMaintenancePage />} />
            <Route path="inventory" element={<InventoryManagementPage />} />
            <Route path="automation" element={<AutomationWorkflowsPage />} />
            <Route path="approvals" element={<ApprovalCenterPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route
              path="audit"
              element={
                <ProtectedRoute allowedRoles={["ADMIN", "MANAGER"]}>
                  <AuditLogsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="users"
              element={
                <ProtectedRoute allowedRoles={["ADMIN"]}>
                  <UserManagementPage />
                </ProtectedRoute>
              }
            />
            <Route path="settings" element={<SystemSettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
