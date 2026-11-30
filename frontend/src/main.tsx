import { StrictMode, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import Login from "./pages/Login";
import "./styles.css";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Animals = lazy(() => import("./pages/Animals"));
const Passport = lazy(() => import("./pages/Passport"));
const Tasks = lazy(() => import("./pages/Tasks"));
const Reviews = lazy(() => import("./pages/Reviews"));
const Quality = lazy(() => import("./pages/Quality"));
const Audit = lazy(() => import("./pages/Audit"));
const ImportPage = lazy(() => import("./pages/Import"));
const Certificate = lazy(() => import("./pages/Certificate"));
const Verify = lazy(() => import("./pages/Verify"));
const NewAnimal = lazy(() => import("./pages/NewAnimal"));
const Genetics = lazy(() => import("./pages/Genetics"));

function Protected() {
  const { meta, loading } = useAuth();
  if (loading) return <Spinner />;
  if (!meta) return <Login />;
  return <Layout />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<Spinner />}>
          <Routes>
            <Route path="/verify" element={<Verify />} />
            <Route element={<Protected />}>
              <Route index element={<Dashboard />} />
              <Route path="animals" element={<Animals />} />
              <Route path="animals/new" element={<NewAnimal />} />
              <Route path="animals/:id" element={<Passport />} />
              <Route path="animals/:id/certificate" element={<Certificate />} />
              <Route path="tasks" element={<Tasks />} />
              <Route path="genetics" element={<Genetics />} />
              <Route path="reviews" element={<Reviews />} />
              <Route path="quality" element={<Quality />} />
              <Route path="audit" element={<Audit />} />
              <Route path="import" element={<ImportPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  </StrictMode>,
);
