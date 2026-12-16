import * as React from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { MemberResponse, UserInvitationResponse } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";
import { formatDateTime } from "@/lib/utils";

export function AcceptInvitationPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();

  const [token, setToken] = React.useState(params.get("token") || "");
  const [preview, setPreview] = React.useState<UserInvitationResponse | null>(null);
  const [previewError, setPreviewError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const nextUrl = encodeURIComponent(`${location.pathname}${location.search}`);

  React.useEffect(() => {
    const raw = (params.get("token") || "").trim();
    if (!raw) {
      setPreview(null);
      setPreviewError(null);
      return;
    }
    let cancelled = false;
    api
      .get<UserInvitationResponse>(`/api/invitations/by-token/${encodeURIComponent(raw)}`, {
        skipUnauthorizedEvent: true,
      })
      .then((data) => {
        if (!cancelled) {
          setPreview(data);
          setPreviewError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setPreview(null);
          setPreviewError(err instanceof ApiError ? err.message : "No se encontró la invitación.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [params]);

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

  const handleDecline = async () => {
    if (!token.trim()) return;
    setBusy(true);
    try {
      await api.post("/api/invitations/decline", { token: token.trim() });
      toast.success("Invitación rechazada.");
      navigate("/app", { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo rechazar la invitación.");
    } finally {
      setBusy(false);
    }
  };

  const unusable = preview && (preview.status !== "pendiente" || !preview.restaurant_name);

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-background">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Invitación de equipo</CardTitle>
          <CardDescription>
            Debes iniciar sesión con el mismo email al que enviaron la invitación.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {previewError && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
              {previewError}
            </div>
          )}

          {preview && (
            <div className="rounded-md border bg-muted/30 p-3 space-y-1 text-sm">
              <p className="font-semibold">{preview.restaurant_name || "Restaurante no disponible"}</p>
              <p className="text-muted-foreground">
                {preview.invited_by || "Alguien"} te invita como <span className="font-medium text-foreground">{preview.role_name}</span>.
              </p>
              <p className="text-xs text-muted-foreground">
                Email: {preview.email} · Estado: {preview.status} · Caduca: {formatDateTime(preview.expires_at)}
              </p>
            </div>
          )}

          {unusable ? (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Esta invitación ya no se puede utilizar ({preview.restaurant_name ? preview.status : "restaurante archivado"}).
              </p>
              <Link to="/app" className="block">
                <Button variant="outline" className="w-full">Volver al inicio</Button>
              </Link>
            </div>
          ) : !user ? (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Inicia sesión o crea tu cuenta para poder aceptar o rechazar esta invitación.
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
              <div className="flex flex-wrap gap-2">
                <Button type="submit" className="flex-1" disabled={busy}>
                  {busy ? "Procesando..." : "Aceptar"}
                </Button>
                <Button type="button" variant="outline" disabled={busy || !token.trim()} onClick={() => void handleDecline()}>
                  Rechazar
                </Button>
                <Link to="/app">
                  <Button type="button" variant="ghost">Cancelar</Button>
                </Link>
              </div>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
