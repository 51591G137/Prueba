import * as React from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { OkMessageResponse } from "@/api/types";
import { ApiStatusBadge } from "@/components/ApiStatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/context/AuthContext";

function AuthShell({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center p-4 bg-background">
      <div className="w-full max-w-md space-y-4">
        <div className="flex items-center justify-between">
          <span className="font-bold text-lg text-primary">Mi Restaurante</span>
          <ApiStatusBadge />
        </div>
        <Card>
          <CardHeader>
            <CardTitle>{title}</CardTitle>
            <CardDescription>{description}</CardDescription>
          </CardHeader>
          <CardContent>{children}</CardContent>
        </Card>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next") || "/app";

  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  if (user) return <Navigate to={next} replace />;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await login(email, password);
      toast.success("Sesión iniciada.");
      navigate(next, { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error al iniciar sesión.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Acceso de personal" description="Inicia sesión con tu email y contraseña.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="login-email">Email</Label>
          <Input
            id="login-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="carlos@restaurante.es"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="login-password">Contraseña</Label>
          <Input
            id="login-password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Entrando..." : "Entrar"}
        </Button>
        <div className="flex justify-between text-xs text-muted-foreground pt-1">
          <Link to={`/registro${next !== "/app" ? `?next=${encodeURIComponent(next)}` : ""}`} className="hover:underline text-primary">
            Crear cuenta
          </Link>
          <Link to="/recuperar" className="hover:underline">
            ¿Olvidaste tu contraseña?
          </Link>
        </div>
        <div className="pt-2 border-t text-center text-xs text-muted-foreground">
          <Link to="/cliente" className="hover:underline text-primary">
            ¿Buscas mesa? Ir a la app de clientes
          </Link>
        </div>
      </form>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next") || "/app";

  const [username, setUsername] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  if (user) return <Navigate to={next} replace />;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await register(username, email, password);
      toast.success("Cuenta creada.");
      navigate(next, { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear la cuenta.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Crear cuenta de personal" description="Regístrate para gestionar tu restaurante o aceptar una invitación.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="reg-name">Nombre para mostrar</Label>
          <Input
            id="reg-name"
            required
            maxLength={80}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Carlos"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="reg-email">Email</Label>
          <Input
            id="reg-email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="carlos@restaurante.es"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="reg-password">Contraseña (mín. 8 caracteres)</Label>
          <Input
            id="reg-password"
            type="password"
            required
            minLength={8}
            maxLength={128}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Creando cuenta..." : "Registrarme"}
        </Button>
        <div className="text-center text-xs text-muted-foreground">
          ¿Ya tienes cuenta?{" "}
          <Link to={`/login${next !== "/app" ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-primary hover:underline">
            Inicia sesión
          </Link>
        </div>
      </form>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = React.useState("");
  const [sentMessage, setSentMessage] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.post<OkMessageResponse>("/api/auth/forgot-password", { email });
      setSentMessage(
        res.message ||
          "Si existe una cuenta con ese email, recibirás un enlace para restablecer la contraseña.",
      );
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error enviando solicitud.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      title="Recuperar contraseña"
      description="En local sin Brevo/SMTP configurado, el enlace con el token aparece en la terminal del backend."
    >
      {sentMessage ? (
        <div className="space-y-4">
          <p className="text-sm rounded-md bg-accent p-3 text-accent-foreground">{sentMessage}</p>
          <div className="flex gap-2">
            <Link to="/restablecer" className="w-full">
              <Button className="w-full">Tengo el token</Button>
            </Link>
            <Link to="/login" className="w-full">
              <Button variant="outline" className="w-full">Volver</Button>
            </Link>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="forgot-email">Email</Label>
            <Input
              id="forgot-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "Enviando..." : "Enviar enlace"}
          </Button>
          <div className="text-center text-xs">
            <Link to="/login" className="text-muted-foreground hover:underline">
              Volver al login
            </Link>
          </div>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [token, setToken] = React.useState(params.get("token") || "");
  const [password, setPassword] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post<OkMessageResponse>("/api/auth/reset-password", { token, password });
      toast.success("Contraseña actualizada. Inicia sesión.");
      navigate("/login", { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo restablecer la contraseña.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Restablecer contraseña" description="Introduce el token de recuperación y tu nueva contraseña.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="reset-token">Token</Label>
          <Input
            id="reset-token"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Pega el token del enlace"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="reset-pass">Nueva contraseña (mín. 8 caracteres)</Label>
          <Input
            id="reset-pass"
            type="password"
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "Guardando..." : "Actualizar contraseña"}
        </Button>
      </form>
    </AuthShell>
  );
}

export function LegacyResetRedirect() {
  const hash = window.location.hash;
  if (hash.includes("restablecer")) {
    const idx = hash.indexOf("?");
    const query = idx >= 0 ? hash.slice(idx) : "";
    return <Navigate to={`/restablecer${query}`} replace />;
  }
  return <Navigate to="/app" replace />;
}
