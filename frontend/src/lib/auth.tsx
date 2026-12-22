"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, getStoredToken, setStoredToken } from "./api";
import type { UserInfo } from "./types";

interface AuthContextValue {
  role: string | null;
  user: UserInfo | null;
  loading: boolean;
  refreshUser: () => Promise<void>;
  setSession: (token: string, role: string, user: UserInfo) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  role: null,
  user: null,
  loading: true,
  refreshUser: async () => {},
  setSession: () => {},
  logout: async () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [role, setRole] = useState<string | null>(null);
  const [user, setUser] = useState<UserInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setRole(null);
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const data = await apiFetch<{ role: string; user: UserInfo }>("/api/auth/me");
      setRole(data.role);
      setUser(data.user);
    } catch {
      setStoredToken(null);
      setRole(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const setSession = useCallback((token: string, nextRole: string, nextUser: UserInfo) => {
    setStoredToken(token);
    setRole(nextRole);
    setUser(nextUser);
    setLoading(false);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setStoredToken(null);
    setRole(null);
    setUser(null);
    router.push("/login");
  }, [router]);

  return (
    <AuthContext.Provider value={{ role, user, loading, refreshUser, setSession, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
