import * as React from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Calendar,
  Clock,
  MapPin,
  Phone,
  Plus,
  Store,
  Trash2,
  UserCheck,
  Users,
  UtensilsCrossed,
} from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type {
  CustomerCreatedResponse,
  CustomerResponse,
  FacilityResponse,
  MenuSectionsResponse,
  ReservationResponse,
  RestaurantResponse,
  TableResponse,
} from "@/api/types";
import { ApiStatusBadge } from "@/components/ApiStatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";

interface DinerProfile {
  id: number;
  name: string;
  manage_token?: string | null;
  is_account?: boolean;
}

const PROFILES_KEY = "diner_profiles";
const ACTIVE_PROFILE_KEY = "active_diner_id";

function loadProfiles(): DinerProfile[] {
  try {
    const raw = localStorage.getItem(PROFILES_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveProfiles(profiles: DinerProfile[]): void {
  try {
    localStorage.setItem(PROFILES_KEY, JSON.stringify(profiles));
  } catch {
    /* ignore storage errors */
  }
}

function loadActiveId(): number | null {
  try {
    const raw = localStorage.getItem(ACTIVE_PROFILE_KEY);
    if (!raw) return null;
    const n = Number(raw);
    return Number.isFinite(n) && n > 0 ? n : null;
  } catch {
    return null;
  }
}

function saveActiveId(id: number | null): void {
  try {
    if (id === null) {
      localStorage.removeItem(ACTIVE_PROFILE_KEY);
    } else {
      localStorage.setItem(ACTIVE_PROFILE_KEY, String(id));
    }
  } catch {
    /* ignore storage errors */
  }
}

function manageHeaders(profile: DinerProfile | null): Record<string, string> {
  if (profile?.manage_token) {
    return { "X-Manage-Token": profile.manage_token };
  }
  return {};
}

function todayISO(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

const TIME_SLOTS: string[] = (() => {
  const slots: string[] = [];
  for (let h = 8; h <= 23; h++) {
    slots.push(`${String(h).padStart(2, "0")}:00`);
    slots.push(`${String(h).padStart(2, "0")}:30`);
  }
  return slots;
})();

function useDinerProfiles() {
  const { user } = useAuth();
  const [profiles, setProfiles] = React.useState<DinerProfile[]>(() => loadProfiles());
  const [activeId, setActiveId] = React.useState<number | null>(() => loadActiveId());

  const activeProfile = React.useMemo(
    () => profiles.find((p) => p.id === activeId) ?? profiles[0] ?? null,
    [profiles, activeId],
  );

  React.useEffect(() => {
    saveProfiles(profiles);
  }, [profiles]);

  React.useEffect(() => {
    saveActiveId(activeProfile?.id ?? null);
  }, [activeProfile]);

  const selectProfile = (id: number) => {
    setActiveId(id);
  };

  const createGuestProfile = async (name: string): Promise<DinerProfile | null> => {
    const trimmed = name.trim();
    if (!trimmed) {
      toast.error("Introduce un nombre para el perfil.");
      return null;
    }
    try {
      const created = await api.post<CustomerCreatedResponse>(
        "/api/customers",
        { name: trimmed },
        { skipUnauthorizedEvent: true },
      );
      const profile: DinerProfile = {
        id: created.id,
        name: created.name,
        manage_token: created.manage_token,
      };
      setProfiles((prev) => [...prev.filter((p) => p.id !== profile.id), profile]);
      setActiveId(profile.id);
      toast.success(`Perfil "${profile.name}" creado.`);
      return profile;
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear el perfil.");
      return null;
    }
  };

  const useMyAccount = async (): Promise<DinerProfile | null> => {
    if (!user) {
      toast.error("Inicia sesión primero para usar tu cuenta.");
      return null;
    }
    try {
      const cust = await api.post<CustomerResponse>(
        "/api/customers/me",
        {},
        { skipUnauthorizedEvent: true },
      );
      const profile: DinerProfile = {
        id: cust.id,
        name: cust.name,
        is_account: true,
      };
      setProfiles((prev) => [...prev.filter((p) => p.id !== profile.id), profile]);
      setActiveId(profile.id);
      toast.success(`Usando perfil de cuenta "${profile.name}".`);
      return profile;
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo vincular tu cuenta.");
      return null;
    }
  };

  const deleteProfile = async (profile: DinerProfile) => {
    try {
      await api.del<{ deleted: boolean }>(`/api/customers/${profile.id}`, {
        headers: manageHeaders(profile),
        skipUnauthorizedEvent: true,
      });
      setProfiles((prev) => prev.filter((p) => p.id !== profile.id));
      toast.success(`Perfil "${profile.name}" eliminado.`);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 401 || err.status === 403)) {
        setProfiles((prev) => prev.filter((p) => p.id !== profile.id));
        toast.info(`Perfil "${profile.name}" retirado de este navegador.`);
      } else {
        toast.error(err instanceof ApiError ? err.message : "No se pudo eliminar el perfil.");
      }
    }
  };

  return {
    user,
    profiles,
    activeProfile,
    selectProfile,
    createGuestProfile,
    useMyAccount,
    deleteProfile,
  };
}

function DinerProfileBar({
  userPresent,
  profiles,
  activeProfile,
  onSelect,
  onCreateGuest,
  onUseAccount,
  onDelete,
}: {
  userPresent: boolean;
  profiles: DinerProfile[];
  activeProfile: DinerProfile | null;
  onSelect: (id: number) => void;
  onCreateGuest: (name: string) => Promise<DinerProfile | null>;
  onUseAccount: () => Promise<DinerProfile | null>;
  onDelete: (p: DinerProfile) => Promise<void>;
}) {
  const [newName, setNewName] = React.useState("");
  const [creating, setCreating] = React.useState(false);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    const created = await onCreateGuest(newName);
    setCreating(false);
    if (created) setNewName("");
  };

  return (
    <Card className="mb-6">
      <CardContent className="pt-4 pb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-muted-foreground">Perfil activo:</span>
          {profiles.length === 0 ? (
            <span className="text-sm text-muted-foreground">Ninguno (crea uno para reservar)</span>
          ) : (
            profiles.map((p) => {
              const active = activeProfile?.id === p.id;
              return (
                <div key={p.id} className="inline-flex items-center gap-1">
                  <Button
                    type="button"
                    size="sm"
                    variant={active ? "default" : "outline"}
                    onClick={() => onSelect(p.id)}
                  >
                    {p.is_account && <UserCheck className="h-3.5 w-3.5 mr-1" />}
                    {p.name}
                  </Button>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    className="h-7 w-7 text-muted-foreground hover:text-destructive"
                    title="Eliminar perfil"
                    onClick={() => void onDelete(p)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              );
            })
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <form onSubmit={handleCreate} className="flex items-center gap-2">
            <Input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Tu nombre..."
              className="h-8 w-40 text-sm"
            />
            <Button type="submit" size="sm" variant="outline" disabled={creating}>
              <Plus className="h-3.5 w-3.5 mr-1" />
              Crear perfil
            </Button>
          </form>
          {userPresent && (
            <Button type="button" size="sm" variant="secondary" onClick={() => void onUseAccount()}>
              <UserCheck className="h-3.5 w-3.5 mr-1" />
              Usar mi cuenta
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function CustomerHomePage() {
  const diner = useDinerProfiles();
  const [tab, setTab] = React.useState<"restaurants" | "reservations">("restaurants");
  const [restaurants, setRestaurants] = React.useState<RestaurantResponse[]>([]);
  const [reservations, setReservations] = React.useState<ReservationResponse[]>([]);
  const [loadingRestaurants, setLoadingRestaurants] = React.useState(true);
  const [loadingReservations, setLoadingReservations] = React.useState(false);

  const [rescheduleTarget, setRescheduleTarget] = React.useState<ReservationResponse | null>(null);
  const [resDate, setResDate] = React.useState(todayISO());
  const [resTime, setResTime] = React.useState("21:00");
  const [resDuration, setResDuration] = React.useState(90);
  const [resGuests, setResGuests] = React.useState(2);
  const [resTableId, setResTableId] = React.useState<number | null>(null);
  const [resTables, setResTables] = React.useState<TableResponse[]>([]);
  const [loadingResTables, setLoadingResTables] = React.useState(false);
  const [savingReschedule, setSavingReschedule] = React.useState(false);

  React.useEffect(() => {
    setLoadingRestaurants(true);
    api
      .get<RestaurantResponse[]>("/api/restaurants", { skipUnauthorizedEvent: true })
      .then(setRestaurants)
      .catch((err) => toast.error(err instanceof ApiError ? err.message : "Error cargando restaurantes"))
      .finally(() => setLoadingRestaurants(false));
  }, []);

  const loadReservations = React.useCallback(async () => {
    if (!diner.activeProfile) {
      setReservations([]);
      return;
    }
    setLoadingReservations(true);
    try {
      const list = await api.get<ReservationResponse[]>(
        `/api/customers/${diner.activeProfile.id}/reservations?from=${todayISO()}`,
        { headers: manageHeaders(diner.activeProfile), skipUnauthorizedEvent: true },
      );
      setReservations(list);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudieron cargar tus reservas.");
    } finally {
      setLoadingReservations(false);
    }
  }, [diner.activeProfile]);

  React.useEffect(() => {
    if (tab === "reservations") {
      void loadReservations();
    }
  }, [tab, loadReservations]);

  const openReschedule = (r: ReservationResponse) => {
    setRescheduleTarget(r);
    setResDate(r.date);
    setResTime(r.time);
    setResDuration(r.duration_minutes);
    setResGuests(r.guests ?? 2);
    setResTableId(r.table_id);
  };

  React.useEffect(() => {
    if (!rescheduleTarget) return;
    let cancelled = false;
    setLoadingResTables(true);
    const params = new URLSearchParams({
      date: resDate,
      time: resTime,
      duration_minutes: String(resDuration),
      exclude_reservation: String(rescheduleTarget.id),
    });
    api
      .get<TableResponse[]>(
        `/api/restaurants/${rescheduleTarget.restaurant_id}/tables?${params.toString()}`,
        { skipUnauthorizedEvent: true },
      )
      .then((list) => {
        if (!cancelled) setResTables(list);
      })
      .catch(() => {
        if (!cancelled) setResTables([]);
      })
      .finally(() => {
        if (!cancelled) setLoadingResTables(false);
      });
    return () => {
      cancelled = true;
    };
  }, [rescheduleTarget, resDate, resTime, resDuration]);

  const handleSaveReschedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rescheduleTarget || !resTableId) return;
    setSavingReschedule(true);
    try {
      await api.patch<ReservationResponse>(
        `/api/reservations/${rescheduleTarget.id}`,
        {
          table_id: resTableId,
          date: resDate,
          time: resTime,
          duration_minutes: resDuration,
          guests: resGuests,
        },
        { headers: manageHeaders(diner.activeProfile), skipUnauthorizedEvent: true },
      );
      toast.success("Reserva actualizada.");
      setRescheduleTarget(null);
      await loadReservations();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo reprogramar la reserva.");
    } finally {
      setSavingReschedule(false);
    }
  };

  const handleCancelReservation = async (r: ReservationResponse) => {
    try {
      await api.post<ReservationResponse>(
        `/api/reservations/${r.id}/cancel`,
        {},
        { headers: manageHeaders(diner.activeProfile), skipUnauthorizedEvent: true },
      );
      toast.success("Reserva cancelada.");
      await loadReservations();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cancelar la reserva.");
    }
  };

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto max-w-5xl px-4 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <UtensilsCrossed className="h-5 w-5 text-primary" />
            <span className="font-semibold text-base">App Clientes</span>
            <ApiStatusBadge />
          </div>
          <div className="flex items-center gap-2">
            <Link to={diner.user ? "/app" : "/login"}>
              <Button variant="ghost" size="sm">
                <Store className="h-4 w-4 mr-1.5" />
                {diner.user ? "Ir a gestión" : "Acceso staff"}
              </Button>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
        <DinerProfileBar
          userPresent={Boolean(diner.user)}
          profiles={diner.profiles}
          activeProfile={diner.activeProfile}
          onSelect={diner.selectProfile}
          onCreateGuest={diner.createGuestProfile}
          onUseAccount={diner.useMyAccount}
          onDelete={diner.deleteProfile}
        />

        <div className="flex gap-2 border-b mb-6">
          <button
            type="button"
            onClick={() => setTab("restaurants")}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              tab === "restaurants"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Restaurantes
          </button>
          <button
            type="button"
            onClick={() => setTab("reservations")}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              tab === "reservations"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Mis reservas
          </button>
        </div>

        {tab === "restaurants" && (
          loadingRestaurants ? (
            <p className="text-sm text-muted-foreground">Cargando restaurantes...</p>
          ) : restaurants.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                No hay restaurantes disponibles todavía.
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {restaurants.map((r) => (
                <Card key={r.id} className="flex flex-col justify-between">
                  <CardHeader>
                    <CardTitle className="text-lg">{r.name}</CardTitle>
                    <CardDescription className="space-y-1">
                      {r.address && (
                        <span className="flex items-center gap-1.5 text-xs">
                          <MapPin className="h-3.5 w-3.5" />
                          {r.address}
                        </span>
                      )}
                      {r.phone && (
                        <span className="flex items-center gap-1.5 text-xs">
                          <Phone className="h-3.5 w-3.5" />
                          {r.phone}
                        </span>
                      )}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Link to={`/cliente/r/${r.id}`}>
                      <Button className="w-full" size="sm">
                        Ver mesas y carta
                      </Button>
                    </Link>
                  </CardContent>
                </Card>
              ))}
            </div>
          )
        )}

        {tab === "reservations" && (
          !diner.activeProfile ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                Crea o selecciona un perfil arriba para consultar tus reservas.
              </CardContent>
            </Card>
          ) : loadingReservations ? (
            <p className="text-sm text-muted-foreground">Cargando reservas...</p>
          ) : reservations.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                No tienes reservas próximas con el perfil "{diner.activeProfile.name}".
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-3">
              {reservations.map((r) => (
                <Card key={r.id}>
                  <CardContent className="py-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold">{r.restaurant}</span>
                        <Badge variant={r.status === "confirmada" ? "default" : "secondary"}>
                          {r.status}
                        </Badge>
                      </div>
                      <div className="text-xs text-muted-foreground flex flex-wrap gap-3">
                        <span className="inline-flex items-center gap-1">
                          <Calendar className="h-3.5 w-3.5" />
                          {r.date}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5" />
                          {r.time} ({r.duration_minutes} min)
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Users className="h-3.5 w-3.5" />
                          Mesa {r.table} · {r.guests ?? r.capacity} pers.
                        </span>
                      </div>
                    </div>
                    {r.status === "confirmada" && (
                      <div className="flex items-center gap-2">
                        <Button size="sm" variant="outline" onClick={() => openReschedule(r)}>
                          Reprogramar
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() => void handleCancelReservation(r)}
                        >
                          Cancelar
                        </Button>
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          )
        )}
      </main>

      <Dialog open={Boolean(rescheduleTarget)} onOpenChange={(o) => !o && setRescheduleTarget(null)}>
        <DialogHeader>
          <DialogTitle>Reprogramar reserva — {rescheduleTarget?.restaurant}</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSaveReschedule} className="space-y-4 mt-2">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>Fecha</Label>
              <Input type="date" value={resDate} onChange={(e) => setResDate(e.target.value)} required />
            </div>
            <div>
              <Label>Hora</Label>
              <select
                value={resTime}
                onChange={(e) => setResTime(e.target.value)}
                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
              >
                {TIME_SLOTS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>Duración (min)</Label>
              <select
                value={resDuration}
                onChange={(e) => setResDuration(Number(e.target.value))}
                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
              >
                {[60, 90, 120, 180].map((d) => (
                  <option key={d} value={d}>
                    {d} min
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label>Comensales</Label>
              <Input
                type="number"
                min={1}
                max={50}
                value={resGuests}
                onChange={(e) => setResGuests(Math.max(1, Number(e.target.value) || 1))}
              />
            </div>
          </div>

          <div>
            <Label>Mesa</Label>
            {loadingResTables ? (
              <p className="text-xs text-muted-foreground mt-1">Comprobando disponibilidad...</p>
            ) : (
              <select
                value={resTableId ?? ""}
                onChange={(e) => setResTableId(Number(e.target.value))}
                className="mt-1 flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                required
              >
                {resTables.map((t) => {
                  const disabled = Boolean(t.reserved) || resGuests > t.capacity;
                  return (
                    <option key={t.id} value={t.id} disabled={disabled}>
                      {t.name} ({t.capacity} pl.) {t.reserved ? "— Reservada" : ""}
                    </option>
                  );
                })}
              </select>
            )}
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setRescheduleTarget(null)}>
              Cerrar
            </Button>
            <Button type="submit" disabled={savingReschedule || !resTableId}>
              {savingReschedule ? "Guardando..." : "Guardar cambios"}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>
    </div>
  );
}

export function CustomerRestaurantPage() {
  const { restaurantId } = useParams();
  const rid = Number(restaurantId);
  const diner = useDinerProfiles();

  const [restaurant, setRestaurant] = React.useState<RestaurantResponse | null>(null);
  const [facilities, setFacilities] = React.useState<FacilityResponse[]>([]);
  const [tab, setTab] = React.useState<"tables" | "menu">("tables");

  const [date, setDate] = React.useState(todayISO());
  const [time, setTime] = React.useState("21:00");
  const [duration, setDuration] = React.useState(90);
  const [guests, setGuests] = React.useState(2);
  const [tables, setTables] = React.useState<TableResponse[]>([]);
  const [loadingTables, setLoadingTables] = React.useState(true);
  const requestSeqRef = React.useRef(0);

  const [menuSections, setMenuSections] = React.useState<MenuSectionsResponse | null>(null);
  const [loadingMenu, setLoadingMenu] = React.useState(false);

  const [bookingTable, setBookingTable] = React.useState<TableResponse | null>(null);
  const [guestNamePrompt, setGuestNamePrompt] = React.useState("");
  const [bookingBusy, setBookingBusy] = React.useState(false);

  React.useEffect(() => {
    if (!Number.isFinite(rid) || rid <= 0) return;
    Promise.all([
      api.get<RestaurantResponse>(`/api/restaurants/${rid}`, { skipUnauthorizedEvent: true }),
      api.get<FacilityResponse[]>(`/api/restaurants/${rid}/facilities`, { skipUnauthorizedEvent: true }),
    ])
      .then(([r, f]) => {
        setRestaurant(r);
        setFacilities(f);
      })
      .catch((err) => toast.error(err instanceof ApiError ? err.message : "Restaurante no encontrado."));
  }, [rid]);

  const loadTables = React.useCallback(async () => {
    if (!Number.isFinite(rid) || rid <= 0) return;
    const seq = ++requestSeqRef.current;
    setLoadingTables(true);
    try {
      const params = new URLSearchParams({
        date,
        time,
        duration_minutes: String(duration),
      });
      const list = await api.get<TableResponse[]>(
        `/api/restaurants/${rid}/tables?${params.toString()}`,
        { skipUnauthorizedEvent: true },
      );
      if (seq === requestSeqRef.current) {
        setTables(list);
      }
    } catch (err) {
      if (seq === requestSeqRef.current) {
        toast.error(err instanceof ApiError ? err.message : "No se pudieron cargar las mesas.");
      }
    } finally {
      if (seq === requestSeqRef.current) {
        setLoadingTables(false);
      }
    }
  }, [rid, date, time, duration]);

  React.useEffect(() => {
    void loadTables();
  }, [loadTables]);

  React.useEffect(() => {
    if (tab !== "menu" || !Number.isFinite(rid) || rid <= 0) return;
    setLoadingMenu(true);
    api
      .get<MenuSectionsResponse>(`/api/restaurants/${rid}/menu/sections`, {
        skipUnauthorizedEvent: true,
      })
      .then(setMenuSections)
      .catch((err) => toast.error(err instanceof ApiError ? err.message : "No se pudo cargar la carta."))
      .finally(() => setLoadingMenu(false));
  }, [tab, rid]);

  const groupedTables = React.useMemo(() => {
    const byFac = new Map<number | null, TableResponse[]>();
    for (const f of facilities) byFac.set(f.id, []);
    for (const t of tables) {
      const key = t.facility_id ?? null;
      const arr = byFac.get(key) ?? [];
      arr.push(t);
      byFac.set(key, arr);
    }
    const groups: Array<{ id: number | null; name: string; tables: TableResponse[] }> = [];
    for (const f of facilities) {
      const list = byFac.get(f.id) ?? [];
      if (list.length > 0) groups.push({ id: f.id, name: f.name, tables: list });
    }
    const unzoned = byFac.get(null);
    if (unzoned && unzoned.length > 0) {
      groups.push({ id: null, name: "Otras mesas", tables: unzoned });
    }
    return groups;
  }, [facilities, tables]);

  const handleConfirmBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bookingTable) return;
    setBookingBusy(true);
    try {
      let profile: DinerProfile | null = diner.activeProfile;
      if (!profile) {
        profile = await diner.createGuestProfile(guestNamePrompt);
        if (!profile) {
          setBookingBusy(false);
          return;
        }
      }
      await api.post<ReservationResponse>(
        "/api/reservations",
        {
          customer_id: profile.id,
          table_id: bookingTable.id,
          date,
          time,
          duration_minutes: duration,
          guests,
        },
        { headers: manageHeaders(profile), skipUnauthorizedEvent: true },
      );
      toast.success(`Mesa ${bookingTable.name} reservada para el ${date} a las ${time}.`);
      setBookingTable(null);
      setGuestNamePrompt("");
      await loadTables();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo completar la reserva.");
    } finally {
      setBookingBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto max-w-5xl px-4 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link to="/cliente">
              <Button variant="ghost" size="sm">
                <ArrowLeft className="h-4 w-4 mr-1" />
                Restaurantes
              </Button>
            </Link>
            <div>
              <h1 className="font-semibold text-base">{restaurant?.name ?? "Restaurante"}</h1>
              {restaurant?.address && (
                <p className="text-xs text-muted-foreground">{restaurant.address}</p>
              )}
            </div>
          </div>
          <ApiStatusBadge />
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
        <DinerProfileBar
          userPresent={Boolean(diner.user)}
          profiles={diner.profiles}
          activeProfile={diner.activeProfile}
          onSelect={diner.selectProfile}
          onCreateGuest={diner.createGuestProfile}
          onUseAccount={diner.useMyAccount}
          onDelete={diner.deleteProfile}
        />

        <div className="flex gap-2 border-b mb-6">
          <button
            type="button"
            onClick={() => setTab("tables")}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              tab === "tables"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Mesas y Reserva
          </button>
          <button
            type="button"
            onClick={() => setTab("menu")}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
              tab === "menu"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Carta de ahora
          </button>
        </div>

        {tab === "tables" && (
          <div className="space-y-6">
            <Card>
              <CardContent className="pt-4 pb-4 grid gap-3 sm:grid-cols-4">
                <div>
                  <Label>Fecha</Label>
                  <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
                </div>
                <div>
                  <Label>Hora</Label>
                  <select
                    value={time}
                    onChange={(e) => setTime(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  >
                    {TIME_SLOTS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <Label>Duración</Label>
                  <select
                    value={duration}
                    onChange={(e) => setDuration(Number(e.target.value))}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm"
                  >
                    {[60, 90, 120, 180].map((d) => (
                      <option key={d} value={d}>
                        {d} min
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <Label>Comensales</Label>
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={guests}
                    onChange={(e) => setGuests(Math.max(1, Number(e.target.value) || 1))}
                  />
                </div>
              </CardContent>
            </Card>

            {loadingTables ? (
              <p className="text-sm text-muted-foreground">Cargando mesas...</p>
            ) : groupedTables.length === 0 ? (
              <Card>
                <CardContent className="py-8 text-center text-sm text-muted-foreground">
                  Este restaurante aún no tiene mesas configuradas.
                </CardContent>
              </Card>
            ) : (
              groupedTables.map((group) => (
                <section key={String(group.id)} className="space-y-3">
                  <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wide">
                    {group.name}
                  </h2>
                  <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
                    {group.tables.map((t) => {
                      const tooSmall = guests > t.capacity;
                      const reserved = Boolean(t.reserved);
                      const canBook = !tooSmall && !reserved;
                      return (
                        <Card key={t.id}>
                          <CardContent className="pt-4 pb-4 flex items-center justify-between gap-2">
                            <div>
                              <div className="font-medium">{t.name}</div>
                              <div className="text-xs text-muted-foreground">
                                Capacidad: {t.capacity} pers.
                              </div>
                              <div className="mt-1.5 flex flex-wrap gap-1">
                                {reserved && <Badge variant="secondary">Reservada</Badge>}
                                {tooSmall && !reserved && (
                                  <Badge variant="outline">Capacidad insuficiente</Badge>
                                )}
                                {canBook && <Badge variant="default">Disponible</Badge>}
                              </div>
                            </div>
                            <Button
                              size="sm"
                              disabled={!canBook}
                              onClick={() => setBookingTable(t)}
                            >
                              Reservar
                            </Button>
                          </CardContent>
                        </Card>
                      );
                    })}
                  </div>
                </section>
              ))
            )}
          </div>
        )}

        {tab === "menu" && (
          loadingMenu ? (
            <p className="text-sm text-muted-foreground">Cargando carta...</p>
          ) : !menuSections || menuSections.sections.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                No hay platos en la carta todavía.
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-6">
              <p className="text-xs text-muted-foreground">
                Disponibilidad calculada según la hora local del restaurante ({menuSections.timezone}).
              </p>
              {menuSections.sections.map((sec) => (
                <section key={String(sec.id)} className="space-y-3">
                  <div className="flex items-center gap-2">
                    <h2 className="text-base font-semibold">{sec.name ?? "Otros platos"}</h2>
                    <Badge variant={sec.available ? "default" : "secondary"}>
                      {sec.available ? "Disponible ahora" : "Fuera de horario"}
                    </Badge>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    {sec.items.map((item) => (
                      <Card key={item.id}>
                        <CardContent className="pt-4 pb-4 flex items-start justify-between gap-3">
                          <div className="space-y-1">
                            <div className="font-medium flex items-center gap-2">
                              {item.name}
                              {!item.available && (
                                <Badge variant="secondary" className="text-[10px]">
                                  No disponible
                                </Badge>
                              )}
                            </div>
                            {item.description && (
                              <p className="text-xs text-muted-foreground">{item.description}</p>
                            )}
                          </div>
                          <span className="font-semibold text-sm whitespace-nowrap">
                            {item.price} €
                          </span>
                        </CardContent>
                      </Card>
                    ))}
                  </div>
                </section>
              ))}
            </div>
          )
        )}
      </main>

      <Dialog open={Boolean(bookingTable)} onOpenChange={(o) => !o && setBookingTable(null)}>
        <DialogHeader>
          <DialogTitle>Confirmar reserva — Mesa {bookingTable?.name}</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleConfirmBooking} className="space-y-4 mt-2">
          <div className="text-sm text-muted-foreground space-y-1">
            <p>
              <strong>Restaurante:</strong> {restaurant?.name}
            </p>
            <p>
              <strong>Fecha y hora:</strong> {date} a las {time} ({duration} min)
            </p>
            <p>
              <strong>Comensales:</strong> {guests}
            </p>
          </div>
          {!diner.activeProfile ? (
            <div>
              <Label>Tu nombre para la reserva</Label>
              <Input
                value={guestNamePrompt}
                onChange={(e) => setGuestNamePrompt(e.target.value)}
                placeholder="Ej. Ana García"
                required
              />
            </div>
          ) : (
            <p className="text-sm">
              Reservando como <strong>{diner.activeProfile.name}</strong>.
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setBookingTable(null)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={bookingBusy}>
              {bookingBusy ? "Reservando..." : "Confirmar reserva"}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>
    </div>
  );
}
