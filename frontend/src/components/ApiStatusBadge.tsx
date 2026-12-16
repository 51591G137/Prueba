import * as React from "react";
import { api } from "@/api/client";
import { Badge } from "@/components/ui/badge";

export function ApiStatusBadge() {
  const [state, setState] = React.useState<"checking" | "ok" | "down">("checking");

  React.useEffect(() => {
    let cancelled = false;
    api
      .get<{ ok: boolean }>("/ready")
      .then((res) => {
        if (!cancelled) setState(res.ok ? "ok" : "down");
      })
      .catch(() => {
        if (!cancelled) setState("down");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (state === "checking") {
    return <Badge variant="secondary">Comprobando API...</Badge>;
  }
  if (state === "ok") {
    return <Badge variant="success">API conectada ({api.baseUrl})</Badge>;
  }
  return <Badge variant="destructive">API sin conexión ({api.baseUrl})</Badge>;
}
