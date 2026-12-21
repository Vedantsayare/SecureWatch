import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, lazy } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";

import { ToastProvider } from "@/design/toast";
import { Checking, LoginPage, RedirectToLogin } from "@/features/auth/LoginPage";
import { RequiredMfaPage } from "@/features/auth/MfaSetup";
import { ApiError } from "@/lib/api";

import { Shell } from "./Shell";
import { AuthProvider, useAuth, useMe } from "./auth";
import { LiveProvider } from "./live";
import { TitleProvider, useTitle } from "./title";

const OverviewPage = lazy(() => import("@/features/overview/OverviewPage"));
const LivePage = lazy(() => import("@/features/live/LivePage"));
const AlertsPage = lazy(() => import("@/features/alerts/AlertsPage"));
const IncidentsPage = lazy(() => import("@/features/incidents/IncidentsPage"));
const IncidentPage = lazy(() => import("@/features/incidents/IncidentPage"));
const EventsPage = lazy(() => import("@/features/events/EventsPage"));
const AddressesPage = lazy(() => import("@/features/ips/AddressesPage"));
const IpPage = lazy(() => import("@/features/ips/IpPage"));
const RulesPage = lazy(() => import("@/features/rules/RulesPage"));
const SensorsPage = lazy(() => import("@/features/sensors/SensorsPage"));
const AuditPage = lazy(() => import("@/features/audit/AuditPage"));
const UsersPage = lazy(() => import("@/features/users/UsersPage"));
const SettingsPage = lazy(() => import("@/features/settings/SettingsPage"));
const ProfilePage = lazy(() => import("@/features/profile/ProfilePage"));

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        // An answer such as "forbidden" or "not found" will not change by asking again.
        retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
}

/** Nothing of the product renders before the server has confirmed the session. */
export function RequireSession() {
  const { state } = useAuth();
  if (state.phase === "checking") return <Checking />;
  if (state.phase === "anonymous") return <RedirectToLogin />;
  if (state.me.mfa_setup_required) return <RequiredMfaPage />;
  return (
    <LiveProvider>
      <Shell />
    </LiveProvider>
  );
}

function Notice({ title, children }: { title: string; children: ReactNode }) {
  useTitle(title);
  return (
    <div className="max-w-md pt-8">
      <h2 className="text-title">{title}</h2>
      <p className="mt-2 text-ink-2">{children}</p>
      <Link to="/" className="link mt-4 inline-block">
        Go to the overview
      </Link>
    </div>
  );
}

/** Keeps the page away from analysts; the server refuses the data independently. */
export function AdminOnly({ children }: { children: ReactNode }) {
  if (useMe().role !== "admin") {
    return (
      <Notice title="403: administrators only">
        Your account does not include this page. Ask an administrator if you need something from it.
      </Notice>
    );
  }
  return children;
}

export function AppRoutes() {
  const admin = (page: ReactNode) => <AdminOnly>{page}</AdminOnly>;
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireSession />}>
        <Route index element={<OverviewPage />} />
        <Route path="live" element={<LivePage />} />
        <Route path="alerts/:id?" element={<AlertsPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="incidents/:id" element={<IncidentPage />} />
        <Route path="events/:id?" element={<EventsPage />} />
        <Route path="ips" element={<AddressesPage />} />
        <Route path="ips/:ip" element={<IpPage />} />
        <Route path="rules" element={admin(<RulesPage />)} />
        <Route path="sensors" element={admin(<SensorsPage />)} />
        <Route path="audit" element={admin(<AuditPage />)} />
        <Route path="users" element={admin(<UsersPage />)} />
        <Route path="settings" element={admin(<SettingsPage />)} />
        <Route path="profile" element={<ProfilePage />} />
        <Route path="*" element={<Notice title="Page not found">There is nothing at this address.</Notice>} />
      </Route>
    </Routes>
  );
}

export function App({ client }: { client: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <TitleProvider>
          <AuthProvider>
            <ToastProvider>
              <AppRoutes />
            </ToastProvider>
          </AuthProvider>
        </TitleProvider>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
