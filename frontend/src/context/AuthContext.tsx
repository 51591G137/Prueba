import * as React from "react";
import { api, getStoredToken, setStoredToken } from "@/api/client";
import type { LoginResponse, UserMeResponse } from "@/api/types";

interface AuthContextValue {
  user: UserMeResponse | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<UserMeResponse>;
  register: (username: string, email: string, password: string) => Promise<UserMeResponse>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = React.useState<UserMeResponse | null>(null);
  const [loading, setLoading] = React.useState<boolean>(() => Boolean(getStoredToken()));

  const refreshUser = React.useCallback(async () => {
    if (!getStoredToken()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api.get<UserMeResponse>("/api/auth/me");
      setUser(me);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  React.useEffect(() => {
    const onUnauthorized = () => {
      setStoredToken(null);
      setUser(null);
    };
    window.addEventListener("auth:unauthorized", onUnauthorized);
    return () => window.removeEventListener("auth:unauthorized", onUnauthorized);
  }, []);

  const login = React.useCallback(async (email: string, password: string) => {
    const res = await api.post<LoginResponse>(
      "/api/auth/login",
      { email, password },
      { skipUnauthorizedEvent: true },
    );
    setStoredToken(res.token);
    setUser(res.user);
    return res.user;
  }, []);

  const register = React.useCallback(
    async (username: string, email: string, password: string) => {
      await api.post<UserMeResponse>("/api/users", { username, email, password });
      return login(email, password);
    },
    [login],
  );

  const logout = React.useCallback(async () => {
    try {
      await api.post("/api/auth/logout", {});
    } catch {
      /* ignore network errors on logout */
    } finally {
      setStoredToken(null);
      setUser(null);
    }
  }, []);

  const logoutAll = React.useCallback(async () => {
    await api.post("/api/auth/logout-all", {});
    setStoredToken(null);
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, logout, logoutAll, refreshUser }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = React.useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
