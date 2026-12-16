import * as React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { AcceptInvitationPage } from "@/pages/AcceptInvitationPage";
import { CustomerHomePage, CustomerRestaurantPage } from "@/pages/CustomerApp";
import {
  ForgotPasswordPage,
  LegacyResetRedirect,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
} from "@/pages/AuthPages";
import { RestaurantDefaultRedirect, RestaurantLayout } from "@/pages/RestaurantLayout";
import { RestaurantsPage } from "@/pages/RestaurantsPage";
import { BarTab } from "@/pages/restaurant/BarTab";
import { BillsTab } from "@/pages/restaurant/BillsTab";
import { KitchenTab } from "@/pages/restaurant/KitchenTab";
import { MenuTab } from "@/pages/restaurant/MenuTab";
import { StaffReservationsTab } from "@/pages/restaurant/StaffReservationsTab";
import { TablesOrdersTab } from "@/pages/restaurant/TablesOrdersTab";
import { TeamTab } from "@/pages/restaurant/TeamTab";

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-muted-foreground">
        Cargando sesión...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/registro" element={<RegisterPage />} />
          <Route path="/recuperar" element={<ForgotPasswordPage />} />
          <Route path="/restablecer" element={<ResetPasswordPage />} />
          <Route path="/restaurante" element={<LegacyResetRedirect />} />
          <Route path="/invitations/accept" element={<AcceptInvitationPage />} />
          <Route path="/invitaciones" element={<AcceptInvitationPage />} />

          <Route
            path="/app"
            element={
              <RequireAuth>
                <RestaurantsPage />
              </RequireAuth>
            }
          />

          <Route
            path="/app/r/:restaurantId"
            element={
              <RequireAuth>
                <RestaurantLayout />
              </RequireAuth>
            }
          >
            <Route index element={<RestaurantDefaultRedirect />} />
            <Route path="mesas" element={<TablesOrdersTab />} />
            <Route path="barra" element={<BarTab />} />
            <Route path="cocina" element={<KitchenTab />} />
            <Route path="carta" element={<MenuTab />} />
            <Route path="facturas" element={<BillsTab />} />
            <Route path="reservas" element={<StaffReservationsTab />} />
            <Route path="equipo" element={<TeamTab />} />
          </Route>

          <Route path="/cliente" element={<CustomerHomePage />} />
          <Route path="/cliente/r/:restaurantId" element={<CustomerRestaurantPage />} />

          <Route path="*" element={<Navigate to="/app" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster richColors position="top-right" />
    </AuthProvider>
  );
}
