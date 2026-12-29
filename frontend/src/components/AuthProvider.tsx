"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { apiFetch, getToken, setToken } from "@/lib/api";

export interface UserInfo {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

export interface ProjectInfo {
  id: string;
  name: string;
  description: string;
  default_budget_usd: number;
  is_default: boolean;
}

interface AuthContextValue {
  user: UserInfo | null;
  projects: ProjectInfo[];
  activeProject: ProjectInfo | null;
  loading: boolean;
  setActiveProjectId: (id: string) => void;
  refreshSession: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  register: (fullName: string, email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const router = useRouter();
  const pathname = usePathname();

  const refreshSession = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setUser(null);
      setProjects([]);
      setLoading(false);
      return;
    }
    try {
      const data = await apiFetch("/api/auth/me");
      setUser(data.user);
      setProjects(data.projects || []);
      if (data.projects?.length) {
        setActiveProjectId((prev) => prev || data.projects[0].id);
      }
    } catch {
      setToken(null);
      setUser(null);
      setProjects([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  useEffect(() => {
    const isAuthPage = pathname === "/login" || pathname === "/register";
    if (!loading && !user && !isAuthPage) {
      router.replace("/login");
    }
    if (!loading && user && isAuthPage) {
      router.replace("/");
    }
  }, [loading, user, pathname, router]);

  const login = async (email: string, password: string) => {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setToken(data.access_token);
    await refreshSession();
    router.push("/");
  };

  const register = async (fullName: string, email: string, password: string) => {
    const data = await apiFetch("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ full_name: fullName, email, password }),
    });
    setToken(data.access_token);
    await refreshSession();
    router.push("/settings?welcome=1");
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    setProjects([]);
    router.push("/login");
  };

  const activeProject = projects.find((p) => p.id === activeProjectId) || projects[0] || null;

  return (
    <AuthContext.Provider
      value={{
        user,
        projects,
        activeProject,
        loading,
        setActiveProjectId,
        refreshSession,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
