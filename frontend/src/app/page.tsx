"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Bot,
  CheckCircle2,
  Coins,
  Command,
  KeyRound,
  Plug,
  Zap,
} from "lucide-react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { Button, PageHeader, StatusBadge } from "@/components/ui";
import { apiFetch, formatCost, formatDuration, formatTokens, timeAgo } from "@/lib/api";

export default function OverviewPage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch("/api/analytics/overview")
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const k = data?.kpis || {};
  const needsProvider = !loading && (k.connected_providers || 0) === 0;

  return (
    <AppShell>
      <PageHeader
        title="Overview"
        description="Real-time telemetry across your autonomous AI workforce, connected model providers, and execution history."
        actions={
          <>
            <Link href="/settings">
              <Button variant="secondary" size="sm">
                <KeyRound className="h-3.5 w-3.5" />
                Providers
              </Button>
            </Link>
            <Link href="/tasks">
              <Button size="sm">
                <Command className="h-3.5 w-3.5" />
                Launch Swarm Task
              </Button>
            </Link>
          </>
        }
      />

      {needsProvider ? (
        <div className="mb-6 rounded-xl border border-amber-500/25 bg-amber-500/[0.06] p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="h-9 w-9 rounded-lg bg-amber-500/15 text-amber-300 flex items-center justify-center shrink-0">
              <KeyRound className="h-4 w-4" />
            </div>
            <div>
              <div className="text-sm font-medium text-zinc-100">Connect your first AI provider to activate your swarm</div>
              <div className="text-xs text-zinc-400 mt-0.5">
                SWARM executes real multi-agent workflows against your own keys (Gemini, OpenAI, Anthropic, OpenRouter, or local Ollama). Keys are encrypted at rest and never exposed in the browser.
              </div>
            </div>
          </div>
          <Link href="/settings" className="shrink-0">
            <Button size="sm">
              Connect Gemini Key
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      ) : null}

      {/* Primary KPI row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 mb-6">
        {[
          { label: "Total / Active Agents", value: `${k.total_agents ?? 0}`, sub: `${k.active_agents ?? 0} active in roster`, icon: Bot },
          { label: "Tasks Completed", value: `${k.completed_tasks ?? 0}`, sub: `${k.in_progress_tasks ?? 0} currently running`, icon: CheckCircle2 },
          { label: "Providers Connected", value: `${k.connected_providers ?? 0}`, sub: `${k.verified_providers ?? 0} live-verified`, icon: Plug },
          { label: "Estimated Spend", value: formatCost(k.total_cost_usd), sub: `${formatTokens(k.total_tokens)} tokens · ${k.api_calls ?? 0} calls`, icon: Coins },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="surface-card rounded-xl p-4">
              <div className="flex items-center justify-between text-xs text-zinc-400">
                <span>{stat.label}</span>
                <Icon className="h-3.5 w-3.5 text-zinc-500" />
              </div>
              <div className="mt-2 font-mono text-2xl font-medium tracking-tight text-zinc-100">{stat.value}</div>
              <div className="mt-1 text-[11.5px] text-zinc-500">{stat.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Main split */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        {/* Token & Spend Trend */}
        <div className="lg:col-span-2 surface-card rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-medium text-zinc-100">Token Throughput (14 days)</h2>
              <p className="text-xs text-zinc-500 mt-0.5">Actual provider token usage logged per completed inference call</p>
            </div>
            <div className="text-right font-mono text-xs text-zinc-400">
              <div className="text-zinc-200">{k.avg_latency_ms ? `${k.avg_latency_ms}ms` : "—"} avg latency</div>
              <div>{k.success_rate ?? 100}% success</div>
            </div>
          </div>
          <div className="h-[220px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.timeseries || []}>
                <defs>
                  <linearGradient id="swarmTokensGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="date" stroke="#52525b" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis stroke="#52525b" fontSize={11} tickLine={false} axisLine={false} width={40} />
                <Tooltip
                  contentStyle={{ background: "#121216", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, fontSize: 12 }}
                  labelStyle={{ color: "#e4e4e7" }}
                />
                <Area type="monotone" dataKey="tokens" stroke="#38bdf8" strokeWidth={2} fill="url(#swarmTokensGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Agent Performance */}
        <div className="surface-card rounded-xl p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-medium text-zinc-100">Agent Roster Performance</h2>
            <Link href="/agents" className="text-xs text-sky-400 hover:text-sky-300 flex items-center gap-0.5">
              Manage <ArrowUpRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="flex-1 space-y-2.5 overflow-y-auto max-h-[220px]">
            {(data?.agent_performance || []).slice(0, 6).map((a: any) => (
              <div key={a.id} className="flex items-center justify-between py-2 border-b border-white/[0.05] last:border-0">
                <div className="min-w-0">
                  <div className="text-[13px] text-zinc-200 font-medium truncate">{a.name}</div>
                  <div className="text-[11px] text-zinc-500">{a.role}</div>
                </div>
                <div className="text-right font-mono text-xs shrink-0">
                  <div className="text-zinc-200">{a.total_runs} runs</div>
                  <div className="text-[11px] text-zinc-500">{a.total_runs ? `${a.success_rate}% ok` : "idle"}</div>
                </div>
              </div>
            ))}
            {!data?.agent_performance?.length ? (
              <div className="text-xs text-zinc-500 py-8 text-center">Deploy agents from the Marketplace to get started.</div>
            ) : null}
          </div>
        </div>
      </div>

      {/* Recent Executions */}
      <div className="surface-card rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/[0.07] flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-medium text-zinc-100">
            <Activity className="h-4 w-4 text-zinc-400" />
            Recent Swarm Executions
          </div>
          <Link href="/history" className="text-xs text-zinc-400 hover:text-zinc-200 flex items-center gap-1">
            Full replay history <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="text-[11px] uppercase tracking-wider text-zinc-500 bg-white/[0.015]">
              <tr>
                <th className="px-5 py-2.5 font-medium">Task</th>
                <th className="px-4 py-2.5 font-medium">Mode</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Tokens</th>
                <th className="px-4 py-2.5 font-medium">Cost</th>
                <th className="px-4 py-2.5 font-medium">Duration</th>
                <th className="px-5 py-2.5 font-medium text-right">When</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {(data?.recent_tasks || []).map((t: any) => (
                <tr key={t.id} className="hover:bg-white/[0.02] transition">
                  <td className="px-5 py-3 font-medium text-zinc-200 max-w-[320px] truncate">
                    <Link href={`/tasks?id=${t.id}`} className="hover:text-sky-400">
                      {t.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-zinc-400 capitalize">{t.resolved_mode}</td>
                  <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                  <td className="px-4 py-3 font-mono text-xs text-zinc-300">{formatTokens(t.total_tokens)}</td>
                  <td className="px-4 py-3 font-mono text-xs text-zinc-300">{formatCost(t.estimated_cost_usd)}</td>
                  <td className="px-4 py-3 font-mono text-xs text-zinc-400">{formatDuration(t.duration_ms)}</td>
                  <td className="px-5 py-3 text-xs text-zinc-500 text-right">{timeAgo(t.created_at)}</td>
                </tr>
              ))}
              {!data?.recent_tasks?.length ? (
                <tr>
                  <td colSpan={7} className="px-5 py-10 text-center text-xs text-zinc-500">
                    <Zap className="h-4 w-4 mx-auto mb-2 text-zinc-600" />
                    No executions yet. Head to{" "}
                    <Link href="/tasks" className="text-sky-400 hover:underline">
                      Task Command Center
                    </Link>{" "}
                    to launch your first multi-agent run.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
