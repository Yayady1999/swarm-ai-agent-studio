"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Shield } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PageHeader } from "@/components/ui";
import { apiFetch, formatCost, formatDuration, formatTokens, timeAgo } from "@/lib/api";

export default function AnalyticsPage() {
  const [data, setData] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([apiFetch("/api/analytics/overview"), apiFetch("/api/analytics/audit-logs")]).then(([o, l]) => {
      setData(o);
      setLogs(l.logs || []);
    });
  }, []);

  const k = data?.kpis || {};

  return (
    <AppShell>
      <PageHeader
        title="Analytics & Usage"
        description="Token consumption, cost attribution by provider and model, execution latency, success rates, and security audit logs."
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5 mb-6">
        {[
          { label: "Total Tokens", value: formatTokens(k.total_tokens) },
          { label: "Total Estimated Spend", value: formatCost(k.total_cost_usd) },
          { label: "Average Latency", value: formatDuration(k.avg_latency_ms) },
          { label: "Success Rate", value: `${k.success_rate ?? 100}%` },
        ].map((s) => (
          <div key={s.label} className="surface-card rounded-xl p-4">
            <div className="text-xs text-zinc-400">{s.label}</div>
            <div className="mt-1.5 font-mono text-2xl font-medium text-zinc-100">{s.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <div className="surface-card rounded-xl p-5">
          <h2 className="text-sm font-medium text-zinc-100 mb-4">Tokens by AI Provider</h2>
          <div className="h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.by_provider || []}>
                <XAxis dataKey="provider" stroke="#52525b" fontSize={11} axisLine={false} tickLine={false} />
                <YAxis stroke="#52525b" fontSize={11} axisLine={false} tickLine={false} width={45} />
                <Tooltip contentStyle={{ background: "#121216", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="tokens" fill="#38bdf8" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="surface-card rounded-xl p-5">
          <h2 className="text-sm font-medium text-zinc-100 mb-4">Model Breakdown</h2>
          <div className="overflow-x-auto max-h-[220px]">
            <table className="w-full text-left text-xs">
              <thead className="text-zinc-500 border-b border-white/[0.07]">
                <tr>
                  <th className="py-2 font-medium">Model</th>
                  <th className="py-2 font-medium">Calls</th>
                  <th className="py-2 font-medium">Tokens</th>
                  <th className="py-2 font-medium text-right">Est. Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05] font-mono">
                {(data?.by_model || []).map((m: any) => (
                  <tr key={`${m.provider}:${m.model}`}>
                    <td className="py-2 text-zinc-200">{m.provider}:{m.model}</td>
                    <td className="py-2 text-zinc-400">{m.calls}</td>
                    <td className="py-2 text-zinc-300">{formatTokens(m.tokens)}</td>
                    <td className="py-2 text-emerald-300 text-right">{formatCost(m.cost)}</td>
                  </tr>
                ))}
                {!data?.by_model?.length ? (
                  <tr><td colSpan={4} className="py-8 text-center text-zinc-500 font-sans">No model usage recorded yet.</td></tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Security Audit Log */}
      <div className="surface-card rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-white/[0.07] flex items-center gap-2 text-sm font-medium text-zinc-100">
          <Shield className="h-4 w-4 text-zinc-400" />
          Security & Activity Audit Log
        </div>
        <div className="max-h-[320px] overflow-y-auto divide-y divide-white/[0.05]">
          {logs.map((l) => (
            <div key={l.id} className="px-5 py-2.5 flex items-center justify-between gap-4 text-xs">
              <div className="flex items-center gap-3 min-w-0">
                <span className="font-mono text-sky-400 shrink-0">{l.action}</span>
                <span className="text-zinc-400 truncate">{l.resource_type} {l.resource_id ? `· ${l.resource_id.slice(0, 8)}` : ""}</span>
              </div>
              <span className="text-zinc-500 font-mono shrink-0">{timeAgo(l.created_at)}</span>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  );
}
