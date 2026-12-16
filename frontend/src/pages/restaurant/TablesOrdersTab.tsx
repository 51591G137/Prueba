import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { Pencil, Plus, Receipt, Trash2, Users } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type {
  BillResponse,
  FacilityResponse,
  ItemResponse,
  OrderResponse,
  PaymentMethodResponse,
  TableDetailResponse,
  TableResponse,
} from "@/api/types";
import { ReceiptDialog } from "@/components/ReceiptDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatEur } from "@/lib/utils";

const STATUS_NEXT: Record<string, { label: string; next: string } | undefined> = {
  pedido: { label: "Preparar", next: "en_preparacion" },
  en_preparacion: { label: "Listo", next: "listo_para_servir" },
  listo_para_servir: { label: "Servido", next: "servido" },
};

export function TablesOrdersTab() {
  const { restaurant, access, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const { user } = useAuth();
  const canManageTables = hasPriv("tables.manage");
  const canOrder = hasPriv("orders.create");
  const canSetStatus = hasPriv("orders.set_status");
  const canCancel = hasPriv("orders.cancel");
  const canBill = !access.kitchen_only && hasPriv("bills.issue");
  const canPay = !access.kitchen_only && hasPriv("bills.pay");
  const canVoid = !access.kitchen_only && hasPriv("bills.void");

  const canEditOrder = (order: OrderResponse) =>
    hasPriv("orders.edit_any") ||
    (hasPriv("orders.edit_own") &&
      order.user_id === user?.id &&
      order.lines.every((l) => l.billed_quantity === 0));

  const [facilities, setFacilities] = React.useState<FacilityResponse[]>([]);
  const [tables, setTables] = React.useState<TableResponse[]>([]);
  const [menu, setMenu] = React.useState<ItemResponse[]>([]);
  const [methods, setMethods] = React.useState<PaymentMethodResponse[]>([]);

  const [selectedTableId, setSelectedTableId] = React.useState<number | null>(null);
  const [tableDetail, setTableDetail] = React.useState<TableDetailResponse | null>(null);
  const [orders, setOrders] = React.useState<OrderResponse[]>([]);
  const [pendingBills, setPendingBills] = React.useState<BillResponse[]>([]);
  const [receiptBillId, setReceiptBillId] = React.useState<number | null>(null);

  // Create / edit facility & table modals
  const [facName, setFacName] = React.useState("");
  const [facModalOpen, setFacModalOpen] = React.useState(false);
  const [editingFac, setEditingFac] = React.useState<FacilityResponse | null>(null);
  const [efName, setEfName] = React.useState("");
  const [efType, setEfType] = React.useState("");
  const [efDesc, setEfDesc] = React.useState("");

  const [tableModalOpen, setTableModalOpen] = React.useState(false);
  const [editingTable, setEditingTable] = React.useState<TableDetailResponse | null>(null);
  const [tName, setTName] = React.useState("");
  const [tCap, setTCap] = React.useState("4");
  const [tFacId, setTFacId] = React.useState("");

  // New order builder state
  const [orderItemId, setOrderItemId] = React.useState("");
  const [orderQty, setOrderQty] = React.useState("1");
  const [orderNote, setOrderNote] = React.useState("");
  const [orderRequests, setOrderRequests] = React.useState("");
  const [cart, setCart] = React.useState<Array<{ item_id: number; name: string; quantity: number; notes?: string }>>([]);

  // Split billing quantities map { lineId: qty }
  const [splitQty, setSplitQty] = React.useState<Record<number, number>>({});
  const [payMethodByBill, setPayMethodByBill] = React.useState<Record<number, string>>({});

  const loadBase = React.useCallback(async () => {
    try {
      const [facs, tbls, items] = await Promise.all([
        api.get<FacilityResponse[]>(`/api/restaurants/${restaurant.id}/facilities`),
        api.get<TableResponse[]>(`/api/restaurants/${restaurant.id}/tables`),
        api.get<ItemResponse[]>(`/api/restaurants/${restaurant.id}/menu`),
      ]);
      setFacilities(facs);
      setTables(tbls);
      const activeItems = items.filter((i) => i.available);
      setMenu(activeItems);
      if (!orderItemId && activeItems.length > 0) {
        setOrderItemId(String(activeItems[0].id));
      }
      if (canPay || hasPriv("payments.manage")) {
        const pms = await api.get<PaymentMethodResponse[]>(`/api/restaurants/${restaurant.id}/payment-methods`);
        setMethods(pms);
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando mesas.");
    }
  }, [restaurant.id, canPay, hasPriv, orderItemId]);

  const loadSelectedTable = React.useCallback(
    async (tableId: number) => {
      try {
        const [detail, tableOrders] = await Promise.all([
          api.get<TableDetailResponse>(`/api/tables/${tableId}`),
          hasPriv("orders.view") ? api.get<OrderResponse[]>(`/api/tables/${tableId}/orders`) : Promise.resolve([]),
        ]);
        setTableDetail(detail);
        setOrders(tableOrders);
        if (detail.pending_bills.length > 0 && (canBill || canPay || hasPriv("bills.view_history"))) {
          const bills = await Promise.all(
            detail.pending_bills.map((b) => api.get<BillResponse>(`/api/bills/${b.id}`)),
          );
          setPendingBills(bills);
        } else {
          setPendingBills([]);
        }
      } catch (err) {
        toast.error(err instanceof ApiError ? err.message : "Error cargando detalle de mesa.");
      }
    },
    [hasPriv, canBill, canPay],
  );

  React.useEffect(() => {
    void loadBase();
  }, [loadBase]);

  React.useEffect(() => {
    if (selectedTableId !== null) {
      void loadSelectedTable(selectedTableId);
    }
  }, [selectedTableId, loadSelectedTable]);

  const refreshAll = async () => {
    await loadBase();
    if (selectedTableId !== null) await loadSelectedTable(selectedTableId);
  };

  const createFacility = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!facName.trim()) return;
    try {
      await api.post(`/api/restaurants/${restaurant.id}/facilities`, { name: facName.trim() });
      setFacName("");
      toast.success("Zona creada.");
      await loadBase();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear la zona.");
    }
  };

  const openEditFacility = (fac: FacilityResponse) => {
    setEditingFac(fac);
    setEfName(fac.name);
    setEfType(fac.location_type || "");
    setEfDesc(fac.description || "");
    setFacModalOpen(true);
  };

  const saveFacility = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingFac) return;
    try {
      await api.patch(`/api/facilities/${editingFac.id}`, {
        name: efName,
        location_type: efType || null,
        description: efDesc || null,
      });
      toast.success("Zona actualizada.");
      setFacModalOpen(false);
      await loadBase();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo actualizar la zona.");
    }
  };

  const deleteFacility = async (id: number) => {
    try {
      await api.del(`/api/facilities/${id}`);
      toast.success("Zona eliminada.");
      setFacModalOpen(false);
      await loadBase();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo eliminar la zona.");
    }
  };

  const openCreateTable = () => {
    setEditingTable(null);
    setTName("");
    setTCap("4");
    setTFacId("");
    setTableModalOpen(true);
  };

  const openEditTable = (detail: TableDetailResponse) => {
    setEditingTable(detail);
    setTName(detail.name);
    setTCap(String(detail.capacity));
    setTFacId(detail.facility_id ? String(detail.facility_id) : "");
    setTableModalOpen(true);
  };

  const saveTable = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      name: tName,
      capacity: Number.parseInt(tCap, 10),
      facility_id: tFacId ? Number.parseInt(tFacId, 10) : null,
    };
    try {
      if (editingTable) {
        await api.patch(`/api/tables/${editingTable.id}`, payload);
        toast.success("Mesa actualizada.");
      } else {
        await api.post(`/api/restaurants/${restaurant.id}/tables`, payload);
        toast.success("Mesa creada.");
      }
      setTableModalOpen(false);
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo guardar la mesa.");
    }
  };

  const archiveTable = async (id: number) => {
    if (!window.confirm("¿Archivar esta mesa?")) return;
    try {
      await api.del(`/api/tables/${id}`);
      if (selectedTableId === id) setSelectedTableId(null);
      toast.success("Mesa archivada.");
      await loadBase();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo archivar la mesa.");
    }
  };

  const addToCart = () => {
    const item = menu.find((m) => String(m.id) === orderItemId);
    const qty = Number.parseInt(orderQty, 10);
    if (!item || Number.isNaN(qty) || qty < 1) return;
    setCart((prev) => [
      ...prev,
      { item_id: item.id, name: item.name, quantity: qty, notes: orderNote.trim() || undefined },
    ]);
    setOrderQty("1");
    setOrderNote("");
  };

  const submitOrder = async () => {
    if (selectedTableId === null || cart.length === 0) return;
    try {
      await api.post(`/api/tables/${selectedTableId}/orders`, {
        requests: orderRequests.trim() || null,
        items: cart.map(({ item_id, quantity, notes }) => ({ item_id, quantity, notes: notes || null })),
      });
      setCart([]);
      setOrderRequests("");
      toast.success("Comanda enviada.");
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear la comanda.");
    }
  };

  const appendCartToOrder = async (orderId: number) => {
    if (cart.length === 0) return;
    try {
      await api.patch(`/api/orders/${orderId}`, {
        add: cart.map(({ item_id, quantity, notes }) => ({ item_id, quantity, notes: notes || null })),
      });
      setCart([]);
      toast.success(`Platos añadidos a la comanda #${orderId}.`);
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudieron añadir los platos.");
    }
  };

  const lowerLineQty = async (lineId: number, nextQty: number) => {
    try {
      await api.patch(`/api/order-items/${lineId}`, { quantity: nextQty });
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo bajar la cantidad.");
    }
  };

  const updateLineStatus = async (lineId: number, status: string) => {
    try {
      await api.patch(`/api/order-items/${lineId}`, { status });
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo actualizar el plato.");
    }
  };

  const cancelLine = async (lineId: number) => {
    try {
      await api.patch(`/api/order-items/${lineId}`, { status: "cancelado" });
      toast.success("Plato cancelado.");
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cancelar el plato.");
    }
  };

  const cancelOrder = async (orderId: number) => {
    try {
      await api.post(`/api/orders/${orderId}/cancel`, {});
      toast.success("Comanda cancelada.");
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cancelar la comanda.");
    }
  };

  const issueAllBill = async () => {
    if (selectedTableId === null) return;
    try {
      await api.post(`/api/tables/${selectedTableId}/bills`, {});
      setSplitQty({});
      toast.success("Factura emitida.");
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo emitir la factura.");
    }
  };

  const issueSplitBill = async () => {
    if (selectedTableId === null) return;
    const items = Object.entries(splitQty)
      .filter(([, q]) => q > 0)
      .map(([id, quantity]) => ({ order_item_id: Number.parseInt(id, 10), quantity }));
    if (items.length === 0) {
      toast.error("Selecciona al menos una unidad para dividir factura.");
      return;
    }
    try {
      await api.post(`/api/tables/${selectedTableId}/bills`, { items });
      setSplitQty({});
      toast.success("Factura parcial emitida.");
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo emitir la factura.");
    }
  };

  const payBill = async (billId: number) => {
    const selectedMethod = payMethodByBill[billId] || (methods[0] ? String(methods[0].id) : "");
    if (!selectedMethod) {
      toast.error("Crea primero un método de pago en «Facturas y Pagos».");
      return;
    }
    try {
      await api.post(`/api/bills/${billId}/pay`, { payment_method_id: Number.parseInt(selectedMethod, 10) });
      toast.success(`Factura #${billId} cobrada.`);
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cobrar la factura.");
    }
  };

  const voidBill = async (billId: number) => {
    try {
      await api.post(`/api/bills/${billId}/void`, {});
      toast.success(`Factura #${billId} anulada.`);
      await refreshAll();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo anular la factura.");
    }
  };

  const facNameById = Object.fromEntries(facilities.map((f) => [f.id, f.name]));
  const tableGroups: Array<{ title: string | null; list: TableResponse[] }> =
    facilities.length > 0
      ? [
          ...facilities
            .map((f) => ({ title: f.name, list: tables.filter((t) => t.facility_id === f.id) }))
            .filter((g) => g.list.length > 0),
          ...(tables.some((t) => !t.facility_id)
            ? [{ title: "Sin zona", list: tables.filter((t) => !t.facility_id) }]
            : []),
        ]
      : [{ title: null, list: tables }];

  return (
    <div className="space-y-6">
      {canManageTables && (
        <Card>
          <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">Zonas:</span>
              {facilities.length === 0 && <span className="text-xs text-muted-foreground">Sin zonas</span>}
              {facilities.map((fac) => (
                <Badge key={fac.id} variant="secondary" className="gap-1.5">
                  {fac.name}
                  <button
                    type="button"
                    onClick={() => openEditFacility(fac)}
                    className="hover:text-primary cursor-pointer"
                    aria-label={`Editar ${fac.name}`}
                  >
                    <Pencil className="h-3 w-3" />
                  </button>
                </Badge>
              ))}
            </div>
            <form onSubmit={createFacility} className="flex items-center gap-2">
              <Input
                value={facName}
                onChange={(e) => setFacName(e.target.value)}
                placeholder="Nueva zona (Terraza, Salón...)"
                className="w-52 h-8"
              />
              <Button type="submit" size="sm" variant="outline">
                Añadir zona
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Mesas ({tables.length})</h2>
            {canManageTables && (
              <Button size="sm" onClick={openCreateTable}>
                <Plus className="h-4 w-4" /> Nueva mesa
              </Button>
            )}
          </div>

          <div className="space-y-4">
            {tableGroups.map((group) => (
              <div key={group.title ?? "__all__"} className="space-y-2">
                {group.title && (
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    {group.title}
                  </h3>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  {group.list.map((t) => (
                    <Card
                      key={t.id}
                      onClick={() => setSelectedTableId(t.id)}
                      className={`cursor-pointer transition-all ${
                        selectedTableId === t.id ? "ring-2 ring-primary" : "hover:border-primary/50"
                      }`}
                    >
                      <CardContent className="p-4 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold">{t.name}</span>
                          <Badge variant={t.status === "ocupada" ? "warning" : "success"}>{t.status}</Badge>
                        </div>
                        <div className="flex items-center justify-between text-xs text-muted-foreground">
                          <span className="inline-flex items-center gap-1">
                            <Users className="h-3.5 w-3.5" /> {t.capacity} pax
                          </span>
                          <span>{t.facility_id ? facNameById[t.facility_id] : "General"}</span>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7">
          {selectedTableId === null || !tableDetail ? (
            <Card>
              <CardContent className="py-16 text-center text-sm text-muted-foreground">
                Selecciona una mesa para tomar comandas, avanzar platos o cobrar.
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-4">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle>{tableDetail.name}</CardTitle>
                    <p className="text-xs text-muted-foreground">
                      Capacidad {tableDetail.capacity} · Estado: {tableDetail.status}
                    </p>
                  </div>
                  {canManageTables && (
                    <div className="flex items-center gap-1">
                      <Button variant="outline" size="sm" onClick={() => openEditTable(tableDetail)}>
                        <Pencil className="h-3.5 w-3.5" /> Editar
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void archiveTable(tableDetail.id)}
                        className="text-destructive"
                      >
                        <Trash2 className="h-4 w-4" /> Archivar
                      </Button>
                    </div>
                  )}
                </CardHeader>

                {canOrder && (
                  <CardContent className="space-y-3 border-t pt-4">
                    <p className="text-sm font-medium">Nueva comanda</p>
                    <div className="grid gap-2 sm:grid-cols-12">
                      <select
                        value={orderItemId}
                        onChange={(e) => setOrderItemId(e.target.value)}
                        className="sm:col-span-5 h-9 rounded-md border border-input bg-card px-2 text-sm"
                      >
                        {menu.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.name} ({formatEur(item.price)})
                          </option>
                        ))}
                      </select>
                      <Input
                        type="number"
                        min={1}
                        max={99}
                        value={orderQty}
                        onChange={(e) => setOrderQty(e.target.value)}
                        className="sm:col-span-2"
                      />
                      <Input
                        placeholder="Nota plato"
                        value={orderNote}
                        onChange={(e) => setOrderNote(e.target.value)}
                        className="sm:col-span-3"
                      />
                      <Button type="button" variant="secondary" onClick={addToCart} className="sm:col-span-2">
                        Añadir
                      </Button>
                    </div>

                    {cart.length > 0 && (
                      <div className="rounded-md border p-3 space-y-2 bg-muted/30">
                        {cart.map((c, idx) => (
                          <div key={idx} className="flex justify-between text-sm">
                            <span>
                              {c.quantity}× {c.name} {c.notes ? `(${c.notes})` : ""}
                            </span>
                            <button
                              type="button"
                              onClick={() => setCart((p) => p.filter((_, i) => i !== idx))}
                              className="text-xs text-destructive cursor-pointer"
                            >
                              Quitar
                            </button>
                          </div>
                        ))}
                        <div className="flex gap-2 pt-1">
                          <Input
                            placeholder="Observaciones generales de la comanda"
                            value={orderRequests}
                            onChange={(e) => setOrderRequests(e.target.value)}
                          />
                          <Button onClick={() => void submitOrder()}>Enviar comanda</Button>
                        </div>
                      </div>
                    )}
                  </CardContent>
                )}
              </Card>

              {orders.length > 0 && (
                <Card>
                  <CardHeader className="flex flex-row items-center justify-between">
                    <CardTitle>Comandas abiertas ({orders.length})</CardTitle>
                    {canBill && (
                      <div className="flex gap-2">
                        <Button size="sm" variant="outline" onClick={() => void issueSplitBill()}>
                          Facturar selección
                        </Button>
                        <Button size="sm" onClick={() => void issueAllBill()}>
                          Facturar todo
                        </Button>
                      </div>
                    )}
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {orders.map((order) => (
                      <div key={order.id} className="rounded-md border p-3 space-y-2">
                        <div className="flex items-center justify-between flex-wrap gap-2">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-sm">Comanda #{order.id}</span>
                            <Badge variant="secondary">{order.status}</Badge>
                            {!access.kitchen_only && (
                              <span className="text-sm font-semibold">{formatEur(order.total)}</span>
                            )}
                          </div>
                          <div className="flex items-center gap-1">
                            {cart.length > 0 && canEditOrder(order) && (
                              <Button
                                variant="secondary"
                                size="sm"
                                onClick={() => void appendCartToOrder(order.id)}
                              >
                                + Añadir carrito
                              </Button>
                            )}
                            {canCancel && (
                              <Button variant="ghost" size="sm" onClick={() => void cancelOrder(order.id)}>
                                Cancelar comanda
                              </Button>
                            )}
                          </div>
                        </div>
                        {order.requests && (
                          <p className="text-xs text-muted-foreground">Nota: {order.requests}</p>
                        )}
                        <div className="space-y-1.5">
                          {order.lines.map((line) => {
                            const next = STATUS_NEXT[line.status];
                            return (
                              <div
                                key={line.id}
                                className="flex flex-wrap items-center justify-between gap-2 text-sm py-1 border-t"
                              >
                                <div>
                                  <span className="font-medium">
                                    {line.quantity}× {line.name}
                                  </span>{" "}
                                  <Badge variant="outline" className="text-[11px]">
                                    {line.status}
                                  </Badge>
                                  <span className="text-xs text-muted-foreground ml-2">
                                    Pendiente facturar: {line.unbilled_quantity}
                                  </span>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  {canBill && line.unbilled_quantity > 0 && (
                                    <Input
                                      type="number"
                                      min={0}
                                      max={line.unbilled_quantity}
                                      value={splitQty[line.id] ?? 0}
                                      onChange={(e) =>
                                        setSplitQty((prev) => ({
                                          ...prev,
                                          [line.id]: Number.parseInt(e.target.value || "0", 10),
                                        }))
                                      }
                                      title="Unidades a facturar"
                                      className="w-16 h-7 text-xs"
                                    />
                                  )}
                                  {canEditOrder(order) &&
                                    line.status !== "cancelado" &&
                                    line.quantity > Math.max(1, line.billed_quantity) && (
                                      <Button
                                        size="sm"
                                        variant="outline"
                                        className="h-7 px-2 text-xs"
                                        onClick={() => void lowerLineQty(line.id, line.quantity - 1)}
                                        title="Quitar 1 unidad"
                                      >
                                        −1
                                      </Button>
                                    )}
                                  {canSetStatus && next && (
                                    <Button
                                      size="sm"
                                      variant="outline"
                                      className="h-7 text-xs"
                                      onClick={() => void updateLineStatus(line.id, next.next)}
                                    >
                                      {next.label}
                                    </Button>
                                  )}
                                  {canCancel && line.status !== "cancelado" && line.billed_quantity === 0 && (
                                    <Button
                                      size="sm"
                                      variant="ghost"
                                      className="h-7 text-xs text-destructive"
                                      onClick={() => void cancelLine(line.id)}
                                    >
                                      Anular
                                    </Button>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}

              {pendingBills.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Facturas pendientes de cobro ({pendingBills.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {pendingBills.map((bill) => (
                      <div key={bill.id} className="rounded-md border p-3 flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <p className="font-semibold text-sm">
                            Factura #{bill.id} — {formatEur(bill.total)}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {(bill.lines ?? []).map((l) => `${l.quantity}× ${l.name}`).join(", ")}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Button variant="outline" size="sm" onClick={() => setReceiptBillId(bill.id)}>
                            <Receipt className="h-3.5 w-3.5" /> Ticket
                          </Button>
                          {canPay && (
                            <>
                              <select
                                value={payMethodByBill[bill.id] || (methods[0] ? String(methods[0].id) : "")}
                                onChange={(e) =>
                                  setPayMethodByBill((prev) => ({ ...prev, [bill.id]: e.target.value }))
                                }
                                className="h-8 rounded-md border border-input bg-card px-2 text-xs"
                              >
                                {methods.map((m) => (
                                  <option key={m.id} value={m.id}>{m.name}</option>
                                ))}
                              </select>
                              <Button size="sm" onClick={() => void payBill(bill.id)}>
                                Cobrar
                              </Button>
                            </>
                          )}
                          {canVoid && (
                            <Button size="sm" variant="destructive" onClick={() => void voidBill(bill.id)}>
                              Anular
                            </Button>
                          )}
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}
            </div>
          )}
        </div>
      </div>

      <Dialog open={facModalOpen} onOpenChange={setFacModalOpen}>
        <DialogHeader>
          <DialogTitle>Editar zona</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveFacility} className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="ef-name">Nombre</Label>
            <Input id="ef-name" required maxLength={80} value={efName} onChange={(e) => setEfName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ef-type">Tipo (opcional)</Label>
            <Input
              id="ef-type"
              maxLength={40}
              value={efType}
              onChange={(e) => setEfType(e.target.value)}
              placeholder="Terraza, Interior, Barra..."
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ef-desc">Descripción (opcional)</Label>
            <Input id="ef-desc" maxLength={200} value={efDesc} onChange={(e) => setEfDesc(e.target.value)} />
          </div>
          <DialogFooter className="justify-between">
            {editingFac && (
              <Button type="button" variant="destructive" onClick={() => void deleteFacility(editingFac.id)}>
                Eliminar zona
              </Button>
            )}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setFacModalOpen(false)}>Cancelar</Button>
              <Button type="submit">Guardar</Button>
            </div>
          </DialogFooter>
        </form>
      </Dialog>

      <Dialog open={tableModalOpen} onOpenChange={setTableModalOpen}>
        <DialogHeader>
          <DialogTitle>{editingTable ? "Editar mesa" : "Nueva mesa"}</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveTable} className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="t-name">Nombre / Número</Label>
            <Input id="t-name" required maxLength={40} value={tName} onChange={(e) => setTName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="t-cap">Capacidad (1-50)</Label>
            <Input id="t-cap" type="number" min={1} max={50} required value={tCap} onChange={(e) => setTCap(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="t-fac">Zona (opcional)</Label>
            <select
              id="t-fac"
              value={tFacId}
              onChange={(e) => setTFacId(e.target.value)}
              className="flex h-9 w-full rounded-md border border-input bg-card px-3 text-sm"
            >
              <option value="">General</option>
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setTableModalOpen(false)}>Cancelar</Button>
            <Button type="submit">{editingTable ? "Guardar" : "Crear mesa"}</Button>
          </DialogFooter>
        </form>
      </Dialog>

      <ReceiptDialog billId={receiptBillId} onClose={() => setReceiptBillId(null)} />
    </div>
  );
}
