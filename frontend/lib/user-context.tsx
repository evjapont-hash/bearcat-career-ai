"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getUserId, setUserId } from "./api";
import type { Integrations, User } from "./types";

interface Ctx {
  user: User | null;
  loading: boolean;
  integrations: Integrations | null;
  signIn: (id: number) => Promise<void>;
  signOut: () => void;
  refresh: () => Promise<void>;
}

const UserCtx = createContext<Ctx | null>(null);

export function UserProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [integrations, setIntegrations] = useState<Integrations | null>(null);

  const refresh = useCallback(async () => {
    if (!getUserId()) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await api<User>("/api/me"));
    } catch {
      setUserId(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    api<Integrations>("/api/health/integrations").then(setIntegrations).catch(() => setIntegrations(null));
  }, [refresh]);

  const signIn = useCallback(
    async (id: number) => {
      setUserId(id);
      setLoading(true);
      await refresh();
    },
    [refresh],
  );

  const signOut = useCallback(() => {
    setUserId(null);
    setUser(null);
  }, []);

  return (
    <UserCtx.Provider value={{ user, loading, integrations, signIn, signOut, refresh }}>{children}</UserCtx.Provider>
  );
}

export function useUser() {
  const c = useContext(UserCtx);
  if (!c) throw new Error("useUser must be inside UserProvider");
  return c;
}
