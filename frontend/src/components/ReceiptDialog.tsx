import * as React from "react";
import { Printer } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { BillReceiptResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { formatDateTime, formatEur } from "@/lib/utils";

interface ReceiptDialogProps {
  billId: number | null;
  onClose: () => void;
}

export function ReceiptDialog({ billId, onClose }: ReceiptDialogProps) {
  const [receipt, setReceipt] = React.useState<BillReceiptResponse | null>(null);
  const [loading, setLoading] = React.useState(false);

  React.useEffect(() => {
    if (billId === null) {
      setReceipt(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    api
      .get<BillReceiptResponse>(`/api/bills/${billId}/receipt`)
      .then((data) => {
        if (!cancelled) setReceipt(data);
      })
      .catch((err) => {
        if (!cancelled) {
          toast.error(err instanceof ApiError ? err.message : "No se pudo cargar el ticket.");
          onClose();
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [billId, onClose]);

  return (
    <Dialog open={billId !== null} onOpenChange={(open) => !open && onClose()} className="max-w-md">
      <DialogHeader className="no-print">
        <DialogTitle>Ticket #{billId}</DialogTitle>
      </DialogHeader>

      {loading && <p className="text-sm text-muted-foreground py-6 text-center">Cargando ticket...</p>}

      {!loading && receipt && (
        <div className="print-receipt space-y-4 text-sm font-mono">
          <div className="text-center border-b pb-3 space-y-1">
            <h3 className="text-base font-bold uppercase">{receipt.restaurant.name}</h3>
            {receipt.restaurant.address && <p className="text-xs">{receipt.restaurant.address}</p>}
            {receipt.restaurant.phone && <p className="text-xs">Tel: {receipt.restaurant.phone}</p>}
            <div className="pt-1 flex justify-center gap-2 text-xs">
              <span>Factura #{receipt.bill_id}</span>
              <span>·</span>
              <span>{receipt.table}</span>
            </div>
            <div className="pt-1">
              <Badge
                variant={
                  receipt.status === "pagada"
                    ? "success"
                    : receipt.status === "anulada"
                      ? "destructive"
                      : "warning"
                }
              >
                {receipt.status.toUpperCase()}
              </Badge>
            </div>
          </div>

          <div className="text-xs space-y-0.5 text-muted-foreground">
            <p>Apertura: {formatDateTime(receipt.open_datetime)}</p>
            {receipt.close_datetime && <p>Cierre: {formatDateTime(receipt.close_datetime)}</p>}
            {receipt.voided_at && <p>Anulada: {formatDateTime(receipt.voided_at)}</p>}
            {receipt.issued_by_username && <p>Atendido por: {receipt.issued_by_username}</p>}
            {receipt.payment_method && <p>Método de pago: {receipt.payment_method}</p>}
          </div>

          <div className="border-t border-b py-2 space-y-1.5">
            {receipt.lines.map((line, idx) => (
              <div key={idx} className="flex justify-between gap-2 text-xs">
                <div className="flex-1">
                  <span className="font-semibold">
                    {line.quantity}x {line.name}
                  </span>
                  <div className="text-[11px] text-muted-foreground">
                    {formatEur(line.unit_price)} · IVA {line.tax_rate}%
                  </div>
                </div>
                <span className="font-semibold whitespace-nowrap">{formatEur(line.subtotal)}</span>
              </div>
            ))}
          </div>

          <div className="space-y-1 text-xs">
            <p className="font-semibold">Desglose de impuestos</p>
            <div className="grid grid-cols-4 text-[11px] text-muted-foreground border-b pb-1">
              <span>Tipo</span>
              <span className="text-right">Base</span>
              <span className="text-right">Cuota</span>
              <span className="text-right">Total</span>
            </div>
            {receipt.tax_breakdown.map((row) => (
              <div key={row.tax_rate} className="grid grid-cols-4 text-xs">
                <span>{row.tax_rate}%</span>
                <span className="text-right">{formatEur(row.tax_base)}</span>
                <span className="text-right">{formatEur(row.tax_amount)}</span>
                <span className="text-right">{formatEur(row.gross_total)}</span>
              </div>
            ))}
          </div>

          <div className="border-t pt-2 flex justify-between items-center text-base font-bold">
            <span>TOTAL</span>
            <span>{formatEur(receipt.total)}</span>
          </div>

          <div className="border border-dashed rounded p-2 text-center text-[11px] text-muted-foreground">
            {receipt.fiscal_qr_placeholder || "Espacio reservado QR VeriFactu (P2)"}
          </div>
        </div>
      )}

      <DialogFooter className="no-print">
        <Button variant="outline" onClick={onClose}>
          Cerrar
        </Button>
        <Button onClick={() => window.print()} disabled={!receipt}>
          <Printer className="h-4 w-4" /> Imprimir / PDF
        </Button>
      </DialogFooter>
    </Dialog>
  );
}
