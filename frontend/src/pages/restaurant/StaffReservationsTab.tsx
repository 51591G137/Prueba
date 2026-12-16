import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { ReservationResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";

export function StaffReservationsTab() {
  const { restaurant } = useOutletContext<RestaurantWorkspaceContext>();
  const today = new Date().toISOString().slice(0, 10);
  const [date, setDate] = React.useState(today);
  const [time, setTime] = React.useState("");
  const [rows, setRows] = React.useState<ReservationResponse[]>([]);

  const load = React.useCallback(async () => {
    try {
      const qs = new URLSearchParams();
      if (date) qs.set("date", date);
      if (time) qs.set("time", time);
      const data = await api.get<ReservationResponse[]>(
        `/api/restaurants/${restaurant.id}/reservations${qs.toString() ? `?${qs.toString()}` : ""}`,
      );
      setRows(data);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando reservas.");
    }
  }, [restaurant.id, date, time]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const cancelReservation = async (id: number) => {
    if (!window.confirm("¿Cancelar esta reserva?")) return;
    try {
      await api.post(`/api/reservations/${id}/cancel`, {});
      toast.success("Reserva cancelada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cancelar la reserva.");
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle>Reservas ({rows.length})</CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-40" />
          <Input type="time" value={time} onChange={(e) => setTime(e.target.value)} className="w-32" />
          <Button variant="outline" size="sm" onClick={() => { setDate(""); setTime(""); }}>
            Ver todas
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground py-8 text-center">No hay reservas confirmadas para este filtro.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Fecha</TableHead>
                <TableHead>Hora</TableHead>
                <TableHead>Duración</TableHead>
                <TableHead>Mesa</TableHead>
                <TableHead>Comensales</TableHead>
                <TableHead>Cliente</TableHead>
                <TableHead>Estado</TableHead>
                <TableHead className="text-right">Acciones</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>{r.date}</TableCell>
                  <TableCell className="font-medium">{r.time}</TableCell>
                  <TableCell>{r.duration_minutes} min</TableCell>
                  <TableCell>{r.table}</TableCell>
                  <TableCell>{r.guests ?? "—"} / {r.capacity}</TableCell>
                  <TableCell>{r.customer}</TableCell>
                  <TableCell>
                    <Badge variant={r.status === "confirmada" ? "success" : "secondary"}>{r.status}</Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    {r.status === "confirmada" && (
                      <Button size="sm" variant="destructive" onClick={() => void cancelReservation(r.id)}>
                        Cancelar
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
