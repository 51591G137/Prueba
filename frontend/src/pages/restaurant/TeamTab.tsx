import * as React from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { InvitationResponse, MemberResponse, RoleResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAuth } from "@/context/AuthContext";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatDateTime } from "@/lib/utils";

export function TeamTab() {
  const { restaurant, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const { user } = useAuth();
  const navigate = useNavigate();
  const canManage = hasPriv("team.manage");

  const [roles, setRoles] = React.useState<RoleResponse[]>([]);
  const [members, setMembers] = React.useState<MemberResponse[]>([]);
  const [invitations, setInvitations] = React.useState<InvitationResponse[]>([]);

  const [inviteEmail, setInviteEmail] = React.useState("");
  const [inviteRole, setInviteRole] = React.useState("waiter");

  const load = React.useCallback(async () => {
    try {
      const [roleList, memberList, inviteList] = await Promise.all([
        api.get<RoleResponse[]>(`/api/restaurants/${restaurant.id}/roles`),
        api.get<MemberResponse[]>(`/api/restaurants/${restaurant.id}/members`),
        canManage
          ? api.get<InvitationResponse[]>(`/api/restaurants/${restaurant.id}/invitations`)
          : Promise.resolve([]),
      ]);
      setRoles(roleList);
      setMembers(memberList);
      setInvitations(inviteList);
      const grantable = roleList.filter((r) => r.grantable && r.code);
      if (grantable.length > 0 && !grantable.some((r) => r.code === inviteRole)) {
        setInviteRole(grantable[0].code ?? "waiter");
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando equipo.");
    }
  }, [restaurant.id, canManage, inviteRole]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const changeRole = async (userId: number, roleCode: string) => {
    try {
      await api.patch(`/api/restaurants/${restaurant.id}/members/${userId}`, { role_code: roleCode });
      toast.success("Rol actualizado.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo cambiar el rol.");
    }
  };

  const removeMember = async (member: MemberResponse) => {
    const isSelf = member.user_id === user?.id;
    const prompt = isSelf
      ? "¿Salir de este restaurante?"
      : `¿Quitar a «${member.username}» del equipo?`;
    if (!window.confirm(prompt)) return;
    try {
      await api.del(`/api/restaurants/${restaurant.id}/members/${member.user_id}`);
      toast.success(isSelf ? "Has salido del restaurante." : "Miembro eliminado.");
      if (isSelf) {
        navigate("/app", { replace: true });
      } else {
        await load();
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo quitar al miembro.");
    }
  };

  const sendInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post(`/api/restaurants/${restaurant.id}/invitations`, {
        email: inviteEmail,
        role_code: inviteRole,
      });
      setInviteEmail("");
      toast.success("Invitación enviada (en local sin Brevo/SMTP, revisa la consola del backend para copiar el enlace).");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo enviar la invitación.");
    }
  };

  const revokeInvite = async (id: number) => {
    try {
      await api.post(`/api/restaurants/${restaurant.id}/invitations/${id}/revoke`, {});
      toast.success("Invitación revocada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo revocar.");
    }
  };

  const grantableRoles = roles.filter((r) => r.grantable && r.code);

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Miembros del equipo ({members.length})</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Nombre</TableHead>
                <TableHead>Rol</TableHead>
                <TableHead>Desde</TableHead>
                <TableHead className="text-right">Acciones</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {members.map((m) => (
                <TableRow key={m.user_id}>
                  <TableCell className="font-medium">
                    {m.username} {m.is_you && <Badge variant="outline">Tú</Badge>}
                    {m.assigned_by && (
                      <p className="text-[11px] font-normal text-muted-foreground">Alta por {m.assigned_by}</p>
                    )}
                  </TableCell>
                  <TableCell>
                    {canManage && m.editable ? (
                      <select
                        value={m.role_code ?? ""}
                        onChange={(e) => void changeRole(m.user_id, e.target.value)}
                        className="h-8 rounded-md border border-input bg-card px-2 text-xs"
                      >
                        {grantableRoles.map((r) => (
                          <option key={r.id} value={r.code ?? ""}>{r.name}</option>
                        ))}
                      </select>
                    ) : (
                      <Badge variant="secondary">{m.role_name}</Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">{formatDateTime(m.assigned_at)}</TableCell>
                  <TableCell className="text-right">
                    {((canManage && m.editable) || m.is_you) && (
                      <Button size="sm" variant="ghost" className="text-destructive" onClick={() => void removeMember(m)}>
                        {m.is_you ? "Salir" : "Quitar"}
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {canManage && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-5 h-fit">
            <CardHeader>
              <CardTitle>Invitar al equipo</CardTitle>
              <CardDescription>
                La persona aceptará el enlace en /invitations/accept con su propia cuenta.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={sendInvite} className="space-y-3">
                <div className="space-y-1.5">
                  <Label htmlFor="inv-email">Email</Label>
                  <Input
                    id="inv-email"
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="camarero@restaurante.es"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="inv-role">Rol</Label>
                  <select
                    id="inv-role"
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-card px-3 text-sm"
                  >
                    {grantableRoles.map((r) => (
                      <option key={r.id} value={r.code ?? ""}>{r.name} ({r.code})</option>
                    ))}
                  </select>
                </div>
                <Button type="submit" className="w-full">Enviar invitación</Button>
              </form>
            </CardContent>
          </Card>

          <Card className="lg:col-span-7">
            <CardHeader>
              <CardTitle>Invitaciones ({invitations.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {invitations.length === 0 && (
                <p className="text-sm text-muted-foreground">No hay invitaciones registradas.</p>
              )}
              {invitations.map((inv) => (
                <div key={inv.id} className="rounded-md border p-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium">{inv.email}</p>
                    <p className="text-xs text-muted-foreground">
                      Rol: {inv.role_name} · Caduca: {formatDateTime(inv.expires_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        inv.status === "aceptada"
                          ? "success"
                          : inv.status === "pendiente"
                            ? "warning"
                            : "secondary"
                      }
                    >
                      {inv.status}
                    </Badge>
                    {inv.status === "pendiente" && (
                      <Button size="sm" variant="outline" onClick={() => void revokeInvite(inv.id)}>
                        Revocar
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
