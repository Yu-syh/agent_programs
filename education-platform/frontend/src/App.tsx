import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { LoadingBlock } from "./components/ui";
import { AdminPage } from "./pages/AdminPage";
import { ComingSoonPage } from "./pages/ComingSoonPage";
import { CompetitionsPage } from "./pages/CompetitionsPage";
import { CoursesPage } from "./pages/CoursesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";

function AppGuard() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="app-loading">
        <LoadingBlock label="正在进入智学云" />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Layout />;
}

function AdminGuard() {
  const { hasRole } = useAuth();
  return hasRole("platform_admin", "school_admin") ? (
    <AdminPage />
  ) : (
    <Navigate to="/app/home" replace />
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/app" element={<AppGuard />}>
        <Route index element={<Navigate to="home" replace />} />
        <Route path="home" element={<DashboardPage />} />
        <Route path="apps" element={<ComingSoonPage kind="apps" />} />
        <Route path="developer" element={<ComingSoonPage kind="developer" />} />
        <Route path="courses" element={<CoursesPage />} />
        <Route path="competitions" element={<CompetitionsPage />} />
        <Route path="admin" element={<AdminGuard />} />
      </Route>
      <Route path="*" element={<Navigate to="/app" replace />} />
    </Routes>
  );
}
