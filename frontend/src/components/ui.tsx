"use client";

import React from "react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}) {
  const variants = {
    primary:
      "bg-zinc-100 text-zinc-950 hover:bg-white font-medium shadow-sm disabled:opacity-45 disabled:cursor-not-allowed",
    secondary:
      "bg-white/[0.05] text-zinc-100 border border-white/[0.1] hover:bg-white/[0.09] hover:border-white/[0.16] disabled:opacity-45",
    ghost: "text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.06] disabled:opacity-40",
    danger: "bg-rose-500/15 text-rose-300 border border-rose-500/25 hover:bg-rose-500/25 disabled:opacity-45",
  };
  const sizes = {
    sm: "h-7 px-2.5 text-xs rounded-md gap-1.5",
    md: "h-9 px-3.5 text-sm rounded-lg gap-2",
    lg: "h-10 px-5 text-sm rounded-lg gap-2",
  };
  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center justify-center transition-all duration-150 cursor-pointer whitespace-nowrap select-none",
        variants[variant],
        sizes[size],
        className
      )}
    >
      {children}
    </button>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = (status || "").toLowerCase();
  const styles: Record<string, string> = {
    completed: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
    verified: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
    builtin_ready: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
    connected: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
    approved: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
    running: "bg-sky-500/10 text-sky-300 border-sky-500/25",
    analyzing: "bg-sky-500/10 text-sky-300 border-sky-500/25",
    planning: "bg-sky-500/10 text-sky-300 border-sky-500/25",
    reviewing: "bg-sky-500/10 text-sky-300 border-sky-500/25",
    synthesizing: "bg-sky-500/10 text-sky-300 border-sky-500/25",
    configured: "bg-amber-500/10 text-amber-300 border-amber-500/25",
    configurable_api: "bg-amber-500/10 text-amber-300 border-amber-500/25",
    webhook_ready: "bg-amber-500/10 text-amber-300 border-amber-500/25",
    awaiting_approval: "bg-amber-500/10 text-amber-300 border-amber-500/25",
    pending: "bg-zinc-500/10 text-zinc-300 border-white/10",
    external_auth_required: "bg-zinc-500/10 text-zinc-400 border-white/10",
    mcp_external_auth: "bg-zinc-500/10 text-zinc-400 border-white/10",
    not_configured: "bg-zinc-500/10 text-zinc-400 border-white/10",
    unconfigured: "bg-zinc-500/10 text-zinc-500 border-white/10",
    failed: "bg-rose-500/10 text-rose-300 border-rose-500/25",
    error: "bg-rose-500/10 text-rose-300 border-rose-500/25",
    rejected: "bg-rose-500/10 text-rose-300 border-rose-500/25",
    cancelled: "bg-zinc-500/15 text-zinc-400 border-white/10",
  };
  const labelMap: Record<string, string> = {
    builtin_ready: "Built-in Ready",
    configurable_api: "API Token Needed",
    webhook_ready: "Webhook Ready",
    mcp_external_auth: "External Auth / MCP",
    external_auth_required: "External Auth",
    awaiting_approval: "Needs Approval",
    not_configured: "Not Configured",
  };
  const cls = styles[s] || "bg-zinc-500/10 text-zinc-300 border-white/10";
  const label = labelMap[s] || s.replace(/_/g, " ");
  const pulse = ["running", "analyzing", "planning", "reviewing", "synthesizing"].includes(s);
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize", cls)}>
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          pulse && "animate-pulse",
          cls.includes("emerald")
            ? "bg-emerald-400"
            : cls.includes("sky")
            ? "bg-sky-400"
            : cls.includes("amber")
            ? "bg-amber-400"
            : cls.includes("rose")
            ? "bg-rose-400"
            : "bg-zinc-400"
        )}
      />
      {label}
    </span>
  );
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between border-b border-white/[0.07] pb-5 mb-6">
      <div>
        <h1 className="text-[22px] font-semibold tracking-[-0.025em] text-zinc-100">{title}</h1>
        <p className="mt-1 text-[13.5px] text-zinc-400 max-w-2xl">{description}</p>
      </div>
      {actions ? <div className="flex items-center gap-2 shrink-0">{actions}</div> : null}
    </div>
  );
}

export function Input({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "h-9 w-full rounded-lg border border-white/[0.1] bg-[#0e0e12] px-3 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-sky-400/60 focus:outline-none focus:ring-2 focus:ring-sky-400/15 transition",
        className
      )}
    />
  );
}

export function Textarea({ className, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={cn(
        "w-full rounded-lg border border-white/[0.1] bg-[#0e0e12] px-3 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-sky-400/60 focus:outline-none focus:ring-2 focus:ring-sky-400/15 transition resize-y",
        className
      )}
    />
  );
}

export function Select({ className, children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={cn(
        "h-9 rounded-lg border border-white/[0.1] bg-[#0e0e12] px-3 text-sm text-zinc-100 focus:border-sky-400/60 focus:outline-none focus:ring-2 focus:ring-sky-400/15 transition",
        className
      )}
    >
      {children}
    </select>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="surface-card rounded-xl p-10 flex flex-col items-center justify-center text-center">
      <div className="h-11 w-11 rounded-xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center mb-3.5 text-zinc-400">
        <Icon className="h-5 w-5" />
      </div>
      <h3 className="text-sm font-medium text-zinc-100">{title}</h3>
      <p className="mt-1 text-xs text-zinc-400 max-w-sm leading-relaxed">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
