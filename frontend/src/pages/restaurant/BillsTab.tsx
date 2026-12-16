import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { Receipt } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { BillResponse, PaymentMethodResponse } from "@/api/types";
import { ReceiptDialog } from "@/components/ReceiptDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatDateTime, formatEur } from "@/lib/utils";

export function BillsTab() {
  const { restaurant, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const canManageMethods = hasPriv("payments.manage");
  const canViewHistory = hasPriv("bills.view_history");
  const canPay = hasPriv("bills.pay");
  const canVoid = hasPriv("bills.void");

  const [methods, setMethods] = React.useState<PaymentMethodResponse[]>([]);
  const [bills, setBills] = React.useState<BillResponse[]>([]);
  const [newMethod, setNewMethod] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState<"todas" | "pendiente" | "pagada" | "anulada">("todas");
  const [payMethodByBill, setPayMethodByBill] = React.useState<Record<number, string>>({});
  const [receiptBillId, setReceiptBillId] = React.useState<number | null>(null);

  const load = React.useCallback(async () => {
    try {
      const [pms, billList] = await Promise.all([
        canPay || canManageMethods
          ? api.get<PaymentMethodResponse[]>(`/api/restaurants/${restaurant.id}/payment-methods`)
          : Promise.resolve([]),
        canViewHistory
          ? api.get<BillResponse[]>(`/api/restaurants/${restaurant.id}/bills`)
          : Promise.resolve([]),
      ]);
      setMethods(pms);
      setBills(billList);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando facturación.");
    }
  }, [restaurant.id, canPay, canManageMethods, canViewHistory]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const addMethod = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMethod.trim()) return;
    try {
      await api.post(`/api/restaurants/${restaurant.id}/payment-methods`, { name: newMethod.trim() });
      setNewMethod("");
      toast.success("Método de pago añadido.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo añadir el método.");
    }
  };

  const deleteMethod = async (id: number) => {
    try {
      await api.del(`/api/payment-methods/${id}`);
      toast.success("Método archivado.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo archivar.");
    }
  };

  const payBill = async (billId: number) => {
    const mid = payMethodByBill[billId] || (methods[0] ? String(methods[0].id) : "");
    if (!mid) {
      toast.error("Añade un método de pago primero.");
      return;
    }
    try {
      await api.post(`/api/bills/${billId}/pay`, { payment_method_id: Number.parseInt(mid, 10) });
      toast.success(`Factura #${billId} cobrada.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cobrar.");
    }
  };

  const voidBill = async (billId: number) => {
    try {
      await api.post(`/api/bills/${billId}/void`, {});
      toast.success(`Factura #${billId} anulada.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo anular.");
    }
  };

  const filteredBills = statusFilter === "todas" ? bills : bills.filter((b) => b.status === statusFilter);

  return (
    <div className="space-y-6">
      {(canPay || canManageMethods) && (
        <Card>
          <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">Métodos de pago:</span>
              {methods.length === 0 && <span className="text-xs text-muted-foreground">Ninguno configurado</span>}
              {methods.map((m) => (
                <Badge key={m.id} variant="secondary" className="gap-1.5">
                  {m.name}
                  {canManageMethods && (
                    <button
                      type="button"
                      onClick={() => void deleteMethod(m.id)}
                      className="hover:text-destructive cursor-pointer"
                    >
                      ×
                    </button>
                  )}
                </Badge>
              ))}
            </div>
            {canManageMethods && (
              <form onSubmit={addMethod} className="flex items-center gap-2">
                <Input
                  value={newMethod}
                  onChange={(e) => setNewMethod(e.target.value)}
                  placeholder="Efectivo, Tarjeta, Bizum..."
                  className="w-52 h-8"
                />
                <Button type="submit" size="sm" variant="outline">
                  Añadir método
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      )}

      {canViewHistory && (
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
            <CardTitle>Historial de facturas ({filteredBills.length})</CardTitle>
            <div className="flex gap-1.5">
              {(["todas", "pendiente", "pagada", "anulada"] as const).map((st) => (
                <Button
                  key={st}
                  size="sm"
                  variant={statusFilter === st ? "default" : "outline"}
                  onClick={() => setStatusFilter(st)}
                >
                  {st}
                </Button>
              ))}
            </div>
          </CardHeader>
          <CardContent>
            {filteredBills.length === 0 ? (
              <p className="text-sm text-muted-foreground py-6 text-center">No hay facturas para mostrar.</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>#</TableHead>
                    <TableHead>Mesa / Barra</TableHead>
                    <TableHead>Estado</TableHead>
                    <TableHead>Total (IVA inc.)</TableHead>
                    <TableHead>Pago</TableHead>
                    <TableHead>Fecha</TableHead>
                    <TableHead className="text-right">Acciones</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredBills.map((bill) => (
                    <TableRow key={bill.id}>
                      <TableCell className="font-medium">#{bill.id}</TableCell>
                      <TableCell>{bill.table || "Barra"}</TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            bill.status === "pagada"
                              ? "success"
                              : bill.status === "anulada"
                                ? "destructive"
                                : "warning"
                          }
                        >
                          {bill.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="font-semibold">{formatEur(bill.total)}</TableCell>
                      <TableCell>{bill.payment_method || "—"}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDateTime(bill.open_datetime)}
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Button size="sm" variant="outline" onClick={() => setReceiptBillId(bill.id)}>
                            <Receipt className="h-3.5 w-3.5" /> Ticket
                          </Button>
                          {bill.status === "pendiente" && canPay && (
                            <>
                              <select
                                value={payMethodByBill[bill.id] || (methods[0] ? String(methods[0].id) : "")}
                                onChange={(e) =>
                                  setPayMethodByBill((p) => ({ ...p, [bill.id]: e.target.value }))
                                }
                                className="h-8 rounded-md border border-input bg-card px-2 text-xs"
                              >
                                {methods.map((m) => (
                                  <option key={m.id} value={m.id}>{m.name}</option>
                                ))}
                              </select>
                              <Button size="sm" onClick={() => void payBill(bill.id)}>Cobrar</Button>
                            </>
                          )}
                          {bill.status === "pendiente" && canVoid && (
                            <Button size="sm" variant="destructive" onClick={() => void voidBill(bill.id)}>
                              Anular
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      <ReceiptDialog billId={receiptBillId} onClose={() => setReceiptBillId(null)} />
    </div>
  );
}
