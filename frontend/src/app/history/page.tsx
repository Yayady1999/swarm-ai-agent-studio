"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Check, ExternalLink, History, ShieldAlert, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, PageHeader, StatusBadge, cn } from "@/components/ui";
import { apiFetch, formatCost, formatDuration, formatTokens, timeAgo } from "@/lib/api";

function HistoryInner() {
  const params = useSearchParams();
  const [tab, setTab] = useState<"tasks" | "approvals">(params.get("tab") === "approvals" ? "approvals" : "tasks");
  const [tasks, setTasks] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);

  const loadAll = async () => {
    const [t, a] = await Promise.all([apiFetch("/api/tasks?limit=100"), apiFetch("/api/approvals")]);
    setTasks(t.tasks || []);
    setApprovals(a.approvals || []);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const decide = async (id: string, decision: "approve" | "reject") => {
    await apiFetch(`/api/approvals/${id}/decide`, {
      method: "POST",
      body: JSON.stringify({ decision, note: `${decision}d via Execution History` }),
    });
    loadAll();
  };

  const pendingCount = approvals.filter((a) => a.status === "pending").length;

  return (
    <AppShell>
      <PageHeader
        title="Execution History & Replay"
        description="Inspect reproducible past swarm runs step-by-step, review costs and model routing decisions, and manage Human-in-the-Loop approvals."
      />

      <div className="flex items-center gap-4 border-b border-white/[0.07] mb-5 text-xs">
        <button
          onClick={() => setTab("tasks")}
          className={cn("pb-2.5 border-b-2 transition cursor-pointer flex items-center gap-1.5", tab === "tasks" ? "border-sky-400 text-zinc-100 font-medium" : "border-transparent text-zinc-400")}
        >
          <History className="h-3.5 w-3.5" /> Task Runs ({tasks.length})
        </button>
        <button
          onClick={() => setTab("approvals")}
          className={cn("pb-2.5 border-b-2 transition cursor-pointer flex items-center gap-1.5", tab === "approvals" ? "border-amber-400 text-zinc-100 font-medium" : "border-transparent text-zinc-400")}
        >
          <ShieldAlert className="h-3.5 w-3.5" /> Human Approvals ({pendingCount} pending)
        </button>
      </div>

      {tab === "tasks" ? (
        <div className="surface-card rounded-xl overflow-hidden">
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
                  <th className="px-4 py-2.5 font-medium">Created</th>
                  <th className="px-5 py-2.5 font-medium text-right">Replay</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {tasks.map((t) => (
                  <tr key={t.id} className="hover:bg-white/[0.02]">
                    <td className="px-5 py-3 font-medium text-zinc-200 max-w-[300px] truncate">{t.title}</td>
                    <td className="px-4 py-3 font-mono text-xs text-zinc-400 capitalize">{t.resolved_mode}</td>
                    <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                    <td className="px-4 py-3 font-mono text-xs text-zinc-300">{formatTokens(t.total_tokens)}</td>
                    <td className="px-4 py-3 font-mono text-xs text-zinc-300">{formatCost(t.estimated_cost_usd)}</td>
                    <td className="px-4 py-3 font-mono text-xs text-zinc-400">{formatDuration(t.duration_ms)}</td>
                    <td className="px-4 py-3 text-xs text-zinc-500">{timeAgo(t.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      <Link href={`/tasks?id=${t.id}`} className="inline-flex items-center gap-1 text-xs text-sky-400 hover:text-sky-300">
                        Inspect <ExternalLink className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
                {!tasks.length ? (
                  <tr>
                    <td colSpan={8} className="px-5 py-10 text-center text-xs text-zinc-500">No executions recorded yet.</td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {approvals.map((a) => (
            <div key={a.id} className="surface-card rounded-xl p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <StatusBadge status={a.status} />
                  <span className="font-mono text-xs text-zinc-300">{a.plugin_id}.{a.tool_name}</span>
                  <span className="text-[11px] text-zinc-500">{a.agent_name}</span>
                </div>
                <p className="text-sm text-zinc-200 mt-1.5">{a.action_summary}</p>
                <pre className="mt-2 text-[11px] font-mono text-zinc-400 bg-[#0a0a0d] border border-white/[0.06] rounded p-2 max-h-24 overflow-auto">
                  {JSON.stringify(a.arguments, null, 2)}
                </pre>
              </div>
              {a.status === "pending" ? (
                <div className="flex items-center gap-2 shrink-0">
                  <Button variant="danger" size="sm" onClick={() => decide(a.id, "reject")}>
                    <X className="h-3.5 w-3.5" /> Reject
                  </Button>
                  <Button size="sm" onClick={() => decide(a.id, "approve")}>
                    <Check className="h-3.5 w-3.5" /> Approve
                  </Button>
                </div>
              ) : null}
            </div>
          ))}
          {!approvals.length ? (
            <div className="surface-card rounded-xl p-8 text-center text-xs text-zinc-500">
              No approval requests yet. Consequential actions (sending emails, Slack posts, destructive writes) pause here automatically.
            </div>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}

export default function HistoryPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#09090b]" />}>
      <HistoryInner />
    </Suspense>
  );
}
