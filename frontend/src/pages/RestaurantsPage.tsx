import * as React from "react";
import { Link } from "react-router-dom";
import { Building2, LogOut, Plus, ShieldAlert, Trash2, UserCog } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { RestaurantResponse, UserInvitationResponse } from "@/api/types";
import { ApiStatusBadge } from "@/components/ApiStatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";

export function RestaurantsPage() {
  const { user, logout, logoutAll, refreshUser } = useAuth();
  const [restaurants, setRestaurants] = React.useState<RestaurantResponse[]>([]);
  const [invitations, setInvitations] = React.useState<UserInvitationResponse[]>([]);
  const [loading, setLoading] = React.useState(true);

  const [createOpen, setCreateOpen] = React.useState(false);
  const [editing, setEditing] = React.useState<RestaurantResponse | null>(null);
  const [rName, setRName] = React.useState("");
  const [rAddress, setRAddress] = React.useState("");
  const [rPhone, setRPhone] = React.useState("");
  const [rTimezone, setRTimezone] = React.useState("Europe/Madrid");

  const [profileOpen, setProfileOpen] = React.useState(false);
  const [uName, setUName] = React.useState(user?.username || "");
  const [uEmail, setUEmail] = React.useState(user?.email || "");
  const [uPassword, setUPassword] = React.useState("");
  const [uCurrentPassword, setUCurrentPassword] = React.useState("");

  const loadRestaurants = React.useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const [list, pendingInvites] = await Promise.all([
        api.get<RestaurantResponse[]>(`/api/users/${user.id}/restaurants`),
        api.get<UserInvitationResponse[]>(`/api/users/${user.id}/invitations`),
      ]);
      setRestaurants(list);
      setInvitations(pendingInvites);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudieron cargar tus restaurantes.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  const answerInvitation = async (inv: UserInvitationResponse, action: "accept" | "decline") => {
    try {
      await api.post(`/api/invitations/${inv.id}/${action}`, {});
      toast.success(
        action === "accept"
          ? `Ahora trabajas en «${inv.restaurant_name || "el restaurante"}».`
          : "Invitación rechazada.",
      );
      await loadRestaurants();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo responder a la invitación.");
    }
  };

  React.useEffect(() => {
    void loadRestaurants();
  }, [loadRestaurants]);

  const openCreate = () => {
    setEditing(null);
    setRName("");
    setRAddress("");
    setRPhone("");
    setRTimezone("Europe/Madrid");
    setCreateOpen(true);
  };

  const openEdit = (rest: RestaurantResponse) => {
    setEditing(rest);
    setRName(rest.name);
    setRAddress(rest.address || "");
    setRPhone(rest.phone || "");
    setRTimezone(rest.timezone);
    setCreateOpen(true);
  };

  const saveRestaurant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    const body = {
      name: rName,
      address: rAddress || null,
      phone: rPhone || null,
      timezone: rTimezone,
    };
    try {
      if (editing) {
        await api.patch(`/api/restaurants/${editing.id}`, body);
        toast.success("Restaurante actualizado.");
      } else {
        await api.post(`/api/users/${user.id}/restaurants`, body);
        toast.success("Restaurante creado.");
      }
      setCreateOpen(false);
      await loadRestaurants();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo guardar el restaurante.");
    }
  };

  const archiveRestaurant = async (rest: RestaurantResponse) => {
    if (!window.confirm(`¿Archivar «${rest.name}»?`)) return;
    try {
      await api.del(`/api/restaurants/${rest.id}`);
      toast.success("Restaurante archivado.");
      await loadRestaurants();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo archivar el restaurante.");
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    const payload: Record<string, unknown> = {
      username: uName,
      email: uEmail,
    };
    if (uPassword) payload.password = uPassword;
    if (uEmail !== user.email || uPassword) {
      payload.current_password = uCurrentPassword;
    }
    try {
      await api.patch(`/api/users/${user.id}`, payload);
      toast.success("Perfil actualizado.");
      setProfileOpen(false);
      setUPassword("");
      setUCurrentPassword("");
      await refreshUser();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo actualizar el perfil.");
    }
  };

  const handleLogoutAll = async () => {
    try {
      await logoutAll();
      toast.success("Sesiones cerradas en todos los dispositivos.");
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cerrando sesiones.");
    }
  };

  const handleDeleteAccount = async () => {
    if (!user || !window.confirm("¿Seguro que quieres eliminar/anonimizar tu cuenta?")) return;
    try {
      await api.del(`/api/users/${user.id}`);
      toast.success("Cuenta eliminada.");
      await logout();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo eliminar la cuenta.");
    }
  };

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="max-w-5xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="font-bold text-lg text-primary">Mi Restaurante</span>
            <ApiStatusBadge />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/cliente">
              <Button variant="ghost" size="sm">App Clientes</Button>
            </Link>
            <Link to="/invitations/accept">
              <Button variant="outline" size="sm">Aceptar invitación</Button>
            </Link>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setUName(user?.username || "");
                setUEmail(user?.email || "");
                setProfileOpen(true);
              }}
            >
              <UserCog className="h-4 w-4" /> {user?.username}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => void logout()}>
              <LogOut className="h-4 w-4" /> Salir
            </Button>
          </div>
        </div>
      </header>

      <main className="max-w-5xl mx-auto p-4 md:p-6 space-y-6">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Tus restaurantes</h1>
            <p className="text-sm text-muted-foreground">
              Selecciona un local para abrir su TPV, barra, cocina, carta o equipo.
            </p>
          </div>
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" /> Nuevo restaurante
          </Button>
        </div>

        {invitations.length > 0 && (
          <Card className="border-primary/40 bg-accent/20">
            <CardHeader className="pb-3">
              <CardTitle className="text-base">Invitaciones para ti ({invitations.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {invitations.map((inv) => (
                <div
                  key={inv.id}
                  className="rounded-md border bg-card p-3 flex flex-wrap items-center justify-between gap-3"
                >
                  <div>
                    <p className="font-medium text-sm">{inv.restaurant_name || `Restaurante #${inv.restaurant_id}`}</p>
                    <p className="text-xs text-muted-foreground">
                      Rol: {inv.role_name}
                      {inv.invited_by ? ` · te invita ${inv.invited_by}` : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button size="sm" onClick={() => void answerInvitation(inv, "accept")}>
                      Aceptar
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => void answerInvitation(inv, "decline")}>
                      Rechazar
                    </Button>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {loading ? (
          <p className="text-sm text-muted-foreground">Cargando restaurantes...</p>
        ) : restaurants.length === 0 ? (
          <Card>
            <CardContent className="py-10 text-center space-y-3">
              <Building2 className="h-10 w-10 mx-auto text-muted-foreground" />
              <p className="text-sm text-muted-foreground">
                Todavía no perteneces a ningún restaurante. Crea el primero o acepta una invitación.
              </p>
              <Button onClick={openCreate}>Crear restaurante</Button>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {restaurants.map((rest) => (
              <Card key={rest.id} className="flex flex-col justify-between">
                <CardHeader>
                  <CardTitle className="flex items-center justify-between gap-2">
                    <span>{rest.name}</span>
                  </CardTitle>
                  <CardDescription>
                    {rest.address || "Sin dirección"} · {rest.timezone}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-center gap-2 pt-0">
                  <Link to={`/app/r/${rest.id}`} className="flex-1">
                    <Button className="w-full" size="sm">Entrar</Button>
                  </Link>
                  <Button variant="outline" size="sm" onClick={() => openEdit(rest)}>
                    Editar
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label="Archivar"
                    onClick={() => void archiveRestaurant(rest)}
                  >
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </main>

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogHeader>
          <DialogTitle>{editing ? "Editar restaurante" : "Nuevo restaurante"}</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveRestaurant} className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="rest-name">Nombre</Label>
            <Input id="rest-name" required maxLength={120} value={rName} onChange={(e) => setRName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rest-address">Dirección (opcional)</Label>
            <Input id="rest-address" maxLength={200} value={rAddress} onChange={(e) => setRAddress(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rest-phone">Teléfono (opcional)</Label>
            <Input id="rest-phone" maxLength={30} value={rPhone} onChange={(e) => setRPhone(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="rest-tz">Zona horaria</Label>
            <select
              id="rest-tz"
              value={rTimezone}
              onChange={(e) => setRTimezone(e.target.value)}
              className="flex h-9 w-full rounded-md border border-input bg-card px-3 text-sm"
            >
              <option value="Europe/Madrid">Europe/Madrid (Península)</option>
              <option value="Atlantic/Canary">Atlantic/Canary (Canarias)</option>
            </select>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>Cancelar</Button>
            <Button type="submit">{editing ? "Guardar" : "Crear"}</Button>
          </DialogFooter>
        </form>
      </Dialog>

      <Dialog open={profileOpen} onOpenChange={setProfileOpen}>
        <DialogHeader>
          <DialogTitle>Mi cuenta</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveProfile} className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="u-name">Nombre</Label>
            <Input id="u-name" required value={uName} onChange={(e) => setUName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="u-email">Email</Label>
            <Input id="u-email" type="email" required value={uEmail} onChange={(e) => setUEmail(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="u-pass">Nueva contraseña (dejar vacío para mantener)</Label>
            <Input
              id="u-pass"
              type="password"
              minLength={8}
              value={uPassword}
              onChange={(e) => setUPassword(e.target.value)}
            />
          </div>
          {(uEmail !== user?.email || uPassword) && (
            <div className="space-y-1.5">
              <Label htmlFor="u-curr">Contraseña actual (obligatoria para cambiar credenciales)</Label>
              <Input
                id="u-curr"
                type="password"
                required
                value={uCurrentPassword}
                onChange={(e) => setUCurrentPassword(e.target.value)}
              />
            </div>
          )}
          <DialogFooter>
            <Button type="submit">Guardar cambios</Button>
          </DialogFooter>
        </form>

        <div className="mt-5 pt-4 border-t space-y-2">
          <Button variant="outline" className="w-full" onClick={() => void handleLogoutAll()}>
            <ShieldAlert className="h-4 w-4" /> Cerrar sesión en todos los dispositivos
          </Button>
          <Button variant="destructive" className="w-full" onClick={() => void handleDeleteAccount()}>
            Eliminar mi cuenta
          </Button>
        </div>
      </Dialog>
    </div>
  );
}
