import * as React from "react";
import { Link, NavLink, Navigate, Outlet, useOutletContext, useParams } from "react-router-dom";
import { ArrowLeft, CalendarDays, ChefHat, Coffee, Receipt, Users, UtensilsCrossed, WalletCards } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { MyAccessResponse, RestaurantResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

export interface RestaurantWorkspaceContext {
  restaurant: RestaurantResponse;
  access: MyAccessResponse;
  hasPriv: (...codes: string[]) => boolean;
}

export function RestaurantLayout() {
  const { restaurantId } = useParams();
  const { user } = useAuth();
  const [restaurant, setRestaurant] = React.useState<RestaurantResponse | null>(null);
  const [access, setAccess] = React.useState<MyAccessResponse | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!restaurantId) return;
    let cancelled = false;
    setError(null);
    Promise.all([
      api.get<RestaurantResponse>(`/api/restaurants/${restaurantId}`),
      api.get<MyAccessResponse>(`/api/restaurants/${restaurantId}/my-access`),
    ])
      .then(([rest, myAccess]) => {
        if (!cancelled) {
          setRestaurant(rest);
          setAccess(myAccess);
        }
      })
      .catch((err) => {
        const msg = err instanceof ApiError ? err.message : "No se pudo cargar el restaurante.";
        if (!cancelled) {
          setError(msg);
          toast.error(msg);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [restaurantId]);

  const hasPriv = React.useCallback(
    (...codes: string[]) => {
      if (!access) return false;
      if (codes.length === 0) return true;
      return codes.some((c) => access.privileges.includes(c));
    },
    [access],
  );

  if (error) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-6 gap-4">
        <p className="text-destructive font-medium">{error}</p>
        <Link to="/app">
          <Button variant="outline">Volver a mis restaurantes</Button>
        </Link>
      </div>
    );
  }

  if (!restaurant || !access) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-muted-foreground">
        Cargando restaurante...
      </div>
    );
  }

  const isKitchenOnly = access.kitchen_only;

  const tabs = [
    {
      to: "mesas",
      label: "Mesas",
      icon: UtensilsCrossed,
      visible: !isKitchenOnly && hasPriv("orders.view", "orders.create", "tables.manage", "bills.issue", "bills.pay"),
    },
    {
      to: "barra",
      label: "Barra",
      icon: Coffee,
      visible: !isKitchenOnly && hasPriv("orders.view", "orders.create", "bills.issue", "bills.pay"),
    },
    {
      to: "cocina",
      label: "Cocina / KDS",
      icon: ChefHat,
      visible: hasPriv("orders.view", "orders.set_status"),
    },
    {
      to: "carta",
      label: "Carta",
      icon: WalletCards,
      visible: !isKitchenOnly,
    },
    {
      to: "facturas",
      label: "Facturas y Pagos",
      icon: Receipt,
      visible: !isKitchenOnly && hasPriv("bills.view_history", "bills.pay", "bills.issue", "payments.manage"),
    },
    {
      to: "reservas",
      label: "Reservas",
      icon: CalendarDays,
      visible: !isKitchenOnly && hasPriv("reservations.manage"),
    },
    {
      to: "equipo",
      label: "Equipo",
      icon: Users,
      visible: true,
    },
  ].filter((t) => t.visible);

  return (
    <div className="min-h-screen flex flex-col bg-background">
      <header className="no-print border-b bg-card sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link to="/app">
              <Button variant="ghost" size="icon" aria-label="Volver">
                <ArrowLeft className="h-4 w-4" />
              </Button>
            </Link>
            <div>
              <h1 className="font-bold text-lg leading-tight">{restaurant.name}</h1>
              <p className="text-xs text-muted-foreground">{restaurant.timezone}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="secondary">{access.role_name}</Badge>
            <span className="text-sm text-muted-foreground">{user?.username}</span>
          </div>
        </div>
        <nav className="max-w-7xl mx-auto px-4 flex gap-1 overflow-x-auto border-t bg-card">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            return (
              <NavLink
                key={tab.to}
                to={tab.to}
                className={({ isActive }) =>
                  cn(
                    "inline-flex items-center gap-1.5 px-3 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap transition-colors",
                    isActive
                      ? "border-primary text-primary"
                      : "border-transparent text-muted-foreground hover:text-foreground",
                  )
                }
              >
                <Icon className="h-4 w-4" />
                {tab.label}
              </NavLink>
            );
          })}
        </nav>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto p-4 md:p-6">
        <Outlet context={{ restaurant, access, hasPriv } satisfies RestaurantWorkspaceContext} />
      </main>
    </div>
  );
}

export function RestaurantDefaultRedirect() {
  const { restaurantId } = useParams();
  const { access } = useOutletContext<RestaurantWorkspaceContext>();
  const defaultTab = access.kitchen_only ? "cocina" : "mesas";
  return <Navigate to={`/app/r/${restaurantId}/${defaultTab}`} replace />;
}
