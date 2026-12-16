import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { KitchenItemResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatDateTime } from "@/lib/utils";

const NEXT_ACTION: Record<string, { label: string; next: string } | undefined> = {
  pedido: { label: "Empezar preparación", next: "en_preparacion" },
  en_preparacion: { label: "Marcar listo", next: "listo_para_servir" },
  listo_para_servir: { label: "Marcar servido", next: "servido" },
};

export function KitchenTab() {
  const { restaurant, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const canSetStatus = hasPriv("orders.set_status");

  const [station, setStation] = React.useState<"cocina" | "barra" | "todos">("cocina");
  const [items, setItems] = React.useState<KitchenItemResponse[]>([]);
  const [autoRefresh, setAutoRefresh] = React.useState(true);

  const load = React.useCallback(async () => {
    try {
      const data = await api.get<KitchenItemResponse[]>(
        `/api/restaurants/${restaurant.id}/kitchen/items?station=${station}`,
      );
      setItems(data);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando cola de preparación.");
    }
  }, [restaurant.id, station]);

  React.useEffect(() => {
    void load();
  }, [load]);

  React.useEffect(() => {
    if (!autoRefresh) return;
    const id = window.setInterval(() => void load(), 10_000);
    return () => window.clearInterval(id);
  }, [autoRefresh, load]);

  const advance = async (lineId: number, status: string) => {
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
          {(["cocina", "barra", "todos"] as const).map((st) => (
            <Button
              key={st}
              size="sm"
              variant={station === st ? "default" : "outline"}
              onClick={() => setStation(st)}
            >
              {st === "cocina" ? "Cocina" : st === "barra" ? "Barra" : "Todos"}
            </Button>
          ))}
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
            No hay platos pendientes en esta estación.
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => {
            const action = NEXT_ACTION[item.status];
            return (
              <Card key={item.line_id}>
                <CardContent className="p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <Badge variant={item.table_id ? "default" : "secondary"}>{item.table_name}</Badge>
                    <Badge
                      variant={
                        item.status === "listo_para_servir"
                          ? "success"
                          : item.status === "en_preparacion"
                            ? "warning"
                            : "outline"
                      }
                    >
                      {item.status}
                    </Badge>
                  </div>
                  <div>
                    <p className="font-semibold text-base">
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
                  {canSetStatus && action && (
                    <Button className="w-full" size="sm" onClick={() => void advance(item.line_id, action.next)}>
                      {action.label}
                    </Button>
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
