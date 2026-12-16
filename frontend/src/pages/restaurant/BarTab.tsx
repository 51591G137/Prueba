import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { Receipt } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { BillResponse, ItemResponse, OrderResponse, PaymentMethodResponse } from "@/api/types";
import { ReceiptDialog } from "@/components/ReceiptDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatEur } from "@/lib/utils";

export function BarTab() {
  const { restaurant, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const { user } = useAuth();
  const canOrder = hasPriv("orders.create");
  const canBill = hasPriv("bills.issue");
  const canPay = hasPriv("bills.pay");

  const canEditOrder = (order: OrderResponse) =>
    hasPriv("orders.edit_any") ||
    (hasPriv("orders.edit_own") &&
      order.user_id === user?.id &&
      order.lines.every((l) => l.billed_quantity === 0));

  const [orders, setOrders] = React.useState<OrderResponse[]>([]);
  const [menu, setMenu] = React.useState<ItemResponse[]>([]);
  const [methods, setMethods] = React.useState<PaymentMethodResponse[]>([]);
  const [itemId, setItemId] = React.useState("");
  const [qty, setQty] = React.useState("1");
  const [requests, setRequests] = React.useState("");
  const [cart, setCart] = React.useState<Array<{ item_id: number; name: string; quantity: number }>>([]);
  const [lastBill, setLastBill] = React.useState<BillResponse | null>(null);
  const [payMethodId, setPayMethodId] = React.useState("");
  const [receiptBillId, setReceiptBillId] = React.useState<number | null>(null);

  const load = React.useCallback(async () => {
    try {
      const [barOrders, items] = await Promise.all([
        api.get<OrderResponse[]>(`/api/restaurants/${restaurant.id}/bar/orders`),
        api.get<ItemResponse[]>(`/api/restaurants/${restaurant.id}/menu`),
      ]);
      setOrders(barOrders);
      const activeItems = items.filter((i) => i.available);
      setMenu(activeItems);
      if (!itemId && activeItems.length > 0) setItemId(String(activeItems[0].id));
      if (canPay || hasPriv("payments.manage")) {
        const pms = await api.get<PaymentMethodResponse[]>(`/api/restaurants/${restaurant.id}/payment-methods`);
        setMethods(pms);
        if (!payMethodId && pms.length > 0) setPayMethodId(String(pms[0].id));
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando barra.");
    }
  }, [restaurant.id, canPay, hasPriv, itemId, payMethodId]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const addToCart = () => {
    const item = menu.find((m) => String(m.id) === itemId);
    const q = Number.parseInt(qty, 10);
    if (!item || Number.isNaN(q) || q < 1) return;
    setCart((prev) => [...prev, { item_id: item.id, name: item.name, quantity: q }]);
    setQty("1");
  };

  const createBarOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (cart.length === 0) return;
    try {
      await api.post(`/api/restaurants/${restaurant.id}/bar/orders`, {
        requests: requests.trim() || null,
        items: cart.map(({ item_id, quantity }) => ({ item_id, quantity })),
      });
      setCart([]);
      setRequests("");
      toast.success("Pedido de barra creado.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear el pedido de barra.");
    }
  };

  const appendCartToOrder = async (orderId: number) => {
    if (cart.length === 0) return;
    try {
      await api.patch(`/api/orders/${orderId}`, {
        add: cart.map(({ item_id, quantity }) => ({ item_id, quantity })),
      });
      setCart([]);
      toast.success(`Platos añadidos a barra #${orderId}.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudieron añadir los platos.");
    }
  };

  const issueBarBill = async (orderId: number) => {
    try {
      const bill = await api.post<BillResponse>(`/api/restaurants/${restaurant.id}/bar/bills`, {
        order_id: orderId,
        table_name: "Barra",
      });
      setLastBill(bill);
      toast.success(`Factura de barra #${bill.id} emitida.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo emitir la factura de barra.");
    }
  };

  const payLastBill = async () => {
    if (!lastBill || !payMethodId) return;
    try {
      const paid = await api.post<BillResponse>(`/api/bills/${lastBill.id}/pay`, {
        payment_method_id: Number.parseInt(payMethodId, 10),
      });
      setLastBill(paid);
      toast.success("Factura de barra cobrada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cobrar.");
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      {canOrder && (
        <Card className="lg:col-span-5 h-fit">
          <CardHeader>
            <CardTitle>Nuevo pedido en barra</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={createBarOrder} className="space-y-3">
              <div className="flex gap-2">
                <select
                  value={itemId}
                  onChange={(e) => setItemId(e.target.value)}
                  className="flex-1 h-9 rounded-md border border-input bg-card px-2 text-sm"
                >
                  {menu.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({formatEur(m.price)})
                    </option>
                  ))}
                </select>
                <Input type="number" min={1} max={99} value={qty} onChange={(e) => setQty(e.target.value)} className="w-20" />
                <Button type="button" variant="secondary" onClick={addToCart}>
                  Añadir
                </Button>
              </div>
              {cart.length > 0 && (
                <div className="rounded-md border p-2.5 space-y-1 text-sm bg-muted/30">
                  {cart.map((c, idx) => (
                    <div key={idx} className="flex justify-between">
                      <span>{c.quantity}× {c.name}</span>
                      <button
                        type="button"
                        onClick={() => setCart((p) => p.filter((_, i) => i !== idx))}
                        className="text-xs text-destructive cursor-pointer"
                      >
                        Quitar
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <div className="space-y-1.5">
                <Label htmlFor="bar-req">Cliente / Referencia (opcional)</Label>
                <Input
                  id="bar-req"
                  placeholder="Ej. Chaqueta azul / Barra esquina"
                  value={requests}
                  onChange={(e) => setRequests(e.target.value)}
                />
              </div>
              <Button type="submit" className="w-full" disabled={cart.length === 0}>
                Crear comanda de barra
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="lg:col-span-7 space-y-4">
        {lastBill && (
          <Card className="border-primary/40 bg-accent/30">
            <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="font-semibold text-sm">
                  Factura Barra #{lastBill.id} · {formatEur(lastBill.total)} ({lastBill.status})
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button size="sm" variant="outline" onClick={() => setReceiptBillId(lastBill.id)}>
                  <Receipt className="h-3.5 w-3.5" /> Ticket
                </Button>
                {lastBill.status === "pendiente" && canPay && (
                  <>
                    <select
                      value={payMethodId}
                      onChange={(e) => setPayMethodId(e.target.value)}
                      className="h-8 rounded-md border border-input bg-card px-2 text-xs"
                    >
                      {methods.map((m) => (
                        <option key={m.id} value={m.id}>{m.name}</option>
                      ))}
                    </select>
                    <Button size="sm" onClick={() => void payLastBill()}>Cobrar</Button>
                  </>
                )}
              </div>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Comandas abiertas en barra ({orders.length})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {orders.length === 0 && (
              <p className="text-sm text-muted-foreground">No hay cuentas de barra abiertas.</p>
            )}
            {orders.map((order) => (
              <div key={order.id} className="rounded-md border p-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm">Barra #{order.id}</span>
                    <Badge variant="secondary">{order.status}</Badge>
                    <span className="font-semibold text-sm">{formatEur(order.total)}</span>
                  </div>
                  {order.requests && <p className="text-xs text-muted-foreground">{order.requests}</p>}
                  <p className="text-xs text-muted-foreground mt-1">
                    {order.lines.map((l) => `${l.quantity}× ${l.name}`).join(", ")}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {cart.length > 0 && canEditOrder(order) && (
                    <Button size="sm" variant="secondary" onClick={() => void appendCartToOrder(order.id)}>
                      + Añadir carrito
                    </Button>
                  )}
                  {canBill && (
                    <Button size="sm" onClick={() => void issueBarBill(order.id)}>
                      Facturar pedido
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <ReceiptDialog billId={receiptBillId} onClose={() => setReceiptBillId(null)} />
    </div>
  );
}
