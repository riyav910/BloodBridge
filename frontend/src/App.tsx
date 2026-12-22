import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { useAuthStore } from '@/store/authStore';
import { LandingPage } from '@/pages/LandingPage';
import { LoginPage } from '@/pages/LoginPage';
import { RegisterPage } from '@/pages/RegisterPage';
import { RequesterDashboard } from '@/dashboards/RequesterDashboard';
import { DonorDashboard } from '@/dashboards/DonorDashboard';
import { InstitutionDashboard } from '@/dashboards/InstitutionDashboard';
import { VerifierDashboard } from '@/dashboards/VerifierDashboard';
import { AdminDashboard } from '@/dashboards/AdminDashboard';

const RequireAuth: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const token = useAuthStore((s) => s.token);
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />

        <Route
          path="/dashboard/requester"
          element={
            <RequireAuth>
              <RequesterDashboard />
            </RequireAuth>
          }
        />
        <Route
          path="/dashboard/donor"
          element={
            <RequireAuth>
              <DonorDashboard />
            </RequireAuth>
          }
        />
        <Route
          path="/dashboard/institution"
          element={
            <RequireAuth>
              <InstitutionDashboard />
            </RequireAuth>
          }
        />
        <Route
          path="/dashboard/verifier"
          element={
            <RequireAuth>
              <VerifierDashboard />
            </RequireAuth>
          }
        />
        <Route
          path="/dashboard/admin"
          element={
            <RequireAuth>
              <AdminDashboard />
            </RequireAuth>
          }
        />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
};

export default App;
