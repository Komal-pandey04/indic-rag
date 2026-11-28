"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, setToken, getToken } from "@/lib/api";
import type { User } from "@/types";

interface AuthCtx {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout: () => Promise<void>;
  updateUser: (patch: { name?: string; preferences?: Partial<User["preferences"]> }) => Promise<void>;
}

const Ctx = createContext<AuthCtx>(null as unknown as AuthCtx);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  useEffect(() => {
    if (!getToken()) {
      setLoading(false);
      return;
    }
    api<User>("/api/auth/me", { noAuthRedirect: true })
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setLoading(false));
  }, []);

  const finish = (r: { access_token: string; user: User }) => {
    setToken(r.access_token);
    qc.clear();
    setUser(r.user);
  };

  const login = useCallback(async (email: string, password: string) => {
    finish(await api("/api/auth/login", { json: { email, password }, noAuthRedirect: true }));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const register = useCallback(async (email: string, password: string, name: string) => {
    finish(await api("/api/auth/register", { json: { email, password, name }, noAuthRedirect: true }));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const logout = useCallback(async () => {
    try {
      await api("/api/auth/logout", { method: "POST", noAuthRedirect: true });
    } catch {
      /* token may already be invalid */
    }
    setToken(null);
    qc.clear();
    setUser(null);
    window.location.href = "/login";
  }, [qc]);

  const updateUser = useCallback(async (patch: { name?: string; preferences?: Partial<User["preferences"]> }) => {
    setUser(await api<User>("/api/auth/me", { method: "PATCH", json: patch }));
  }, []);

  return <Ctx.Provider value={{ user, loading, login, register, logout, updateUser }}>{children}</Ctx.Provider>;
}
