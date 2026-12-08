import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import DashboardPage from "./pages/DashboardPage";
import UploadMaterialsPage from "./pages/UploadMaterialsPage";
import TopicMapPage from "./pages/TopicMapPage";
import DiagnosticQuizPage from "./pages/DiagnosticQuizPage";
import RevisionPlanPage from "./pages/RevisionPlanPage";
import ExplainTopicPage from "./pages/ExplainTopicPage";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Verifying session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <Layout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DashboardPage />} />
            <Route path="upload" element={<UploadMaterialsPage />} />
            <Route path="topics" element={<TopicMapPage />} />
            <Route path="quiz" element={<DiagnosticQuizPage />} />
            <Route path="revision" element={<RevisionPlanPage />} />
            <Route path="explain" element={<ExplainTopicPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
