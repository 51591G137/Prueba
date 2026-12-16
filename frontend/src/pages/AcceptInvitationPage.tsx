import * as React from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { MemberResponse } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";

export function AcceptInvitationPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();

  const [token, setToken] = React.useState(params.get("token") || "");
  const [busy, setBusy] = React.useState(false);

  const nextUrl = encodeURIComponent(`${location.pathname}${location.search}`);

  const handleAccept = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    setBusy(true);
    try {
      const member = await api.post<MemberResponse>("/api/invitations/accept", {
        token: token.trim(),
      });
      toast.success(`Invitación aceptada con rol «${member.role_name}».`);
      navigate("/app", { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo aceptar la invitación.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-background">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Aceptar invitación de equipo</CardTitle>
          <CardDescription>
            Debes iniciar sesión con el mismo email al que enviaron la invitación.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {!user ? (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Inicia sesión o crea tu cuenta para poder aceptar esta invitación.
              </p>
              <div className="flex gap-2">
                <Link to={`/login?next=${nextUrl}`} className="flex-1">
                  <Button className="w-full">Iniciar sesión</Button>
                </Link>
                <Link to={`/registro?next=${nextUrl}`} className="flex-1">
                  <Button variant="outline" className="w-full">Registrarme</Button>
                </Link>
              </div>
            </div>
          ) : (
            <form onSubmit={handleAccept} className="space-y-4">
              <p className="text-xs text-muted-foreground">
                Conectado como <span className="font-medium text-foreground">{user.email}</span>
              </p>
              <div className="space-y-1.5">
                <Label htmlFor="invite-token">Token de invitación</Label>
                <Input
                  id="invite-token"
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Pega el token de la invitación"
                />
              </div>
              <div className="flex gap-2">
                <Button type="submit" className="flex-1" disabled={busy}>
                  {busy ? "Aceptando..." : "Aceptar invitación"}
                </Button>
                <Link to="/app">
                  <Button variant="outline">Cancelar</Button>
                </Link>
              </div>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
