import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { KitchenItemResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatDateTime } from "@/lib/utils";

const COLUMNS = [
  { status: "pedido", title: "Por empezar", nextLabel: "Empezar", nextStatus: "en_preparacion", prevStatus: null },
  {
    status: "en_preparacion",
    title: "En preparación",
    nextLabel: "Listo",
    nextStatus: "listo_para_servir",
    prevStatus: "pedido",
  },
  {
    status: "listo_para_servir",
    title: "Listos para servir",
    nextLabel: "Servido",
    nextStatus: "servido",
    prevStatus: "en_preparacion",
  },
] as const;

function elapsedMinutes(item: KitchenItemResponse): number {
  const iso = item.status === "pedido" ? item.created_at : item.status_updated_at || item.created_at;
  if (!iso) return 0;
  const ms = Date.now() - Date.parse(iso);
  return Number.isNaN(ms) ? 0 : Math.max(0, Math.round(ms / 60_000));
}

export function KitchenTab() {
  const { restaurant, access, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const canSetStatus = hasPriv("orders.set_status");

  const [station, setStation] = React.useState<"cocina" | "barra" | "todos">("cocina");
  const [items, setItems] = React.useState<KitchenItemResponse[]>([]);
  const [autoRefresh, setAutoRefresh] = React.useState(true);

  const effectiveStation = access.kitchen_only ? "cocina" : station;

  const load = React.useCallback(async () => {
    try {
      const data = await api.get<KitchenItemResponse[]>(
        `/api/restaurants/${restaurant.id}/kitchen/items?station=${effectiveStation}`,
      );
      setItems(data);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando cola de preparación.");
    }
  }, [restaurant.id, effectiveStation]);

  React.useEffect(() => {
    void load();
  }, [load]);

  React.useEffect(() => {
    if (!autoRefresh) return;
    const id = window.setInterval(() => void load(), 10_000);
    return () => window.clearInterval(id);
  }, [autoRefresh, load]);

  const setStatus = async (lineId: number, status: string) => {
    try {
      await api.patch(`/api/order-items/${lineId}`, { status });
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cambiar el estado.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {!access.kitchen_only ? (
            (["cocina", "barra", "todos"] as const).map((st) => (
              <Button
                key={st}
                size="sm"
                variant={station === st ? "default" : "outline"}
                onClick={() => setStation(st)}
              >
                {st === "cocina" ? "Cocina" : st === "barra" ? "Barra" : "Todos"}
              </Button>
            ))
          ) : (
            <Badge variant="secondary">Solo cocina</Badge>
          )}
        </div>
        <div className="flex items-center gap-3">
          <label className="text-xs flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
            />
            Auto-actualizar (10s)
          </label>
          <Button size="sm" variant="outline" onClick={() => void load()}>
            <RefreshCw className="h-3.5 w-3.5" /> Actualizar
          </Button>
        </div>
      </div>

      {items.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-sm text-muted-foreground">
            No hay nada que preparar ahora en esta estación.
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-3">
          {COLUMNS.map((col) => {
            const colItems = items.filter((item) => item.status === col.status);
            return (
              <Card key={col.status}>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base flex items-center justify-between">
                    <span>{col.title}</span>
                    <Badge variant="secondary">{colItems.length}</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {colItems.length === 0 ? (
                    <p className="text-xs text-muted-foreground">Nada.</p>
                  ) : (
                    colItems.map((item) => {
                      const mins = elapsedMinutes(item);
                      return (
                        <div key={item.line_id} className="rounded-md border p-3 space-y-2">
                          <div className="flex items-center justify-between gap-2">
                            <Badge variant={item.table_id ? "default" : "secondary"}>{item.table_name}</Badge>
                            <Badge variant={mins >= 15 ? "warning" : "outline"}>{mins} min</Badge>
                          </div>
                          <div>
                            <p className="font-semibold text-sm">
                              {item.quantity}× {item.item_name}
                            </p>
                            {item.notes && <p className="text-xs text-amber-700 mt-1">Nota plato: {item.notes}</p>}
                            {item.order_requests && (
                              <p className="text-xs text-muted-foreground mt-0.5">Comanda: {item.order_requests}</p>
                            )}
                            <p className="text-[11px] text-muted-foreground mt-1">
                              Pedido #{item.order_id} · {formatDateTime(item.created_at)}
                            </p>
                          </div>
                          {canSetStatus && (
                            <div className="flex gap-2">
                              {col.prevStatus && (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  onClick={() => void setStatus(item.line_id, col.prevStatus)}
                                >
                                  Atrás
                                </Button>
                              )}
                              <Button
                                size="sm"
                                className="flex-1"
                                onClick={() => void setStatus(item.line_id, col.nextStatus)}
                              >
                                {col.nextLabel}
                              </Button>
                            </div>
                          )}
                        </div>
                      );
                    })
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
