"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bot,
  Brain,
  Command,
  GitBranch,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  Plug,
  Settings,
  ShieldAlert,
  Store,
  Swords,
  X,
} from "lucide-react";
import { useAuth } from "./AuthProvider";
import { apiFetch } from "@/lib/api";
import { cn } from "./ui";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/tasks", label: "Task Command Center", icon: Command },
  { href: "/agents", label: "Agent Studio", icon: Bot },
  { href: "/marketplace", label: "Agent Marketplace", icon: Store },
  { href: "/plugins", label: "Plugins & Integrations", icon: Plug },
  { href: "/arena", label: "Model Arena", icon: Swords },
  { href: "/workflows", label: "Workflow Builder", icon: GitBranch },
  { href: "/memory", label: "Memory Bank", icon: Brain },
  { href: "/history", label: "Execution History", icon: History },
  { href: "/analytics", label: "Analytics & Usage", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { user, activeProject, loading, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [statusPulse, setStatusPulse] = useState<{
    connectedProviders: number;
    verifiedProviders: number;
    pendingApprovals: number;
  }>({ connectedProviders: 0, verifiedProviders: 0, pendingApprovals: 0 });

  useEffect(() => {
    if (!user) return;
    let active = true;
    const load = () => {
      apiFetch("/api/analytics/overview")
        .then((d) => {
          if (!active) return;
          setStatusPulse({
            connectedProviders: d.kpis?.connected_providers || 0,
            verifiedProviders: d.kpis?.verified_providers || 0,
            pendingApprovals: d.kpis?.pending_approvals || 0,
          });
        })
        .catch(() => {});
    };
    load();
    const timer = setInterval(load, 20000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user, pathname]);

  if (loading) {
    return (
      <div className="min-h-screen bg-[#09090b] flex items-center justify-center">
        <div className="flex items-center gap-3 text-sm text-zinc-400">
          <div className="h-4 w-4 rounded-full border-2 border-zinc-700 border-t-sky-400 animate-spin" />
          Initializing SWARM Studio...
        </div>
      </div>
    );
  }

  if (!user) return null;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0d0d10] border-r border-white/[0.07]">
      {/* Brand header */}
      <div className="flex items-center justify-between px-4 h-14 border-b border-white/[0.07]">
        <Link href="/" className="flex items-center gap-2.5 group">
          <div className="h-7 w-7 rounded-lg bg-zinc-100 text-zinc-950 flex items-center justify-center font-mono text-xs font-bold tracking-tight">
            SW
          </div>
          <div className="leading-none">
            <div className="text-[13.5px] font-semibold tracking-[0.06em] text-zinc-100">SWARM</div>
            <div className="text-[10px] text-zinc-500 mt-0.5 tracking-wide">Orchestration Studio</div>
          </div>
        </Link>
        <button className="lg:hidden text-zinc-400 hover:text-zinc-100" onClick={() => setMobileOpen(false)}>
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-[13px] transition-colors",
                active
                  ? "bg-white/[0.08] text-zinc-100 font-medium"
                  : "text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04]"
              )}
            >
              <Icon className={cn("h-4 w-4 shrink-0", active ? "text-sky-400" : "text-zinc-500")} />
              <span className="truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Live Provider Status Mini Card */}
      <div className="px-3 pb-2">
        <Link
          href="/settings"
          className="block rounded-lg border border-white/[0.07] bg-white/[0.02] hover:bg-white/[0.04] p-2.5 transition"
        >
          <div className="flex items-center justify-between text-[11px] text-zinc-400">
            <span className="flex items-center gap-1.5">
              <Activity className="h-3 w-3 text-emerald-400" />
              AI Providers
            </span>
            <span className="font-mono text-zinc-200">
              {statusPulse.verifiedProviders > 0
                ? `${statusPulse.verifiedProviders} verified`
                : statusPulse.connectedProviders > 0
                ? `${statusPulse.connectedProviders} configured`
                : "0 connected"}
            </span>
          </div>
          {statusPulse.connectedProviders === 0 ? (
            <div className="mt-1 text-[10.5px] text-amber-300/90">Connect Gemini key to start →</div>
          ) : null}
        </Link>
      </div>

      {/* User footer */}
      <div className="p-3 border-t border-white/[0.07] flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="text-[12.5px] font-medium text-zinc-200 truncate">{user.full_name}</div>
          <div className="text-[11px] text-zinc-500 truncate">{activeProject?.name || user.email}</div>
        </div>
        <button
          onClick={logout}
          title="Sign out"
          className="h-7 w-7 rounded-md flex items-center justify-center text-zinc-500 hover:text-zinc-200 hover:bg-white/[0.06] transition shrink-0"
        >
          <LogOut className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#09090b]">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-[248px] shrink-0 sticky top-0 h-screen">{sidebarContent}</aside>

      {/* Mobile drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-[260px] h-full">{sidebarContent}</div>
          <div className="flex-1 bg-black/60 backdrop-blur-xs" onClick={() => setMobileOpen(false)} />
        </div>
      ) : null}

      {/* Main area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 shrink-0 border-b border-white/[0.07] bg-[#09090b]/85 backdrop-blur-md sticky top-0 z-30 flex items-center justify-between px-4 lg:px-7">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden h-8 w-8 rounded-md border border-white/[0.1] flex items-center justify-center text-zinc-300"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="text-xs text-zinc-400 flex items-center gap-2">
              <span className="text-zinc-500">Workspace</span>
              <span className="text-zinc-600">/</span>
              <span className="text-zinc-200 font-medium">{activeProject?.name || "Primary Workspace"}</span>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            {statusPulse.pendingApprovals > 0 ? (
              <Link
                href="/history?tab=approvals"
                className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-300 hover:bg-amber-500/15 transition"
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                {statusPulse.pendingApprovals} approval{statusPulse.pendingApprovals === 1 ? "" : "s"} pending
              </Link>
            ) : null}
            <Link
              href="/tasks"
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-100 text-zinc-950 hover:bg-white px-3 h-8 text-xs font-medium transition"
            >
              <Command className="h-3.5 w-3.5" />
              New Task
            </Link>
          </div>
        </header>

        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-7 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
