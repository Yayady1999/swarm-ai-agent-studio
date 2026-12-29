"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Bot, Check, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, PageHeader } from "@/components/ui";
import { apiFetch } from "@/lib/api";

export default function MarketplacePage() {
  const [templates, setTemplates] = useState<any[]>([]);
  const [deployedIds, setDeployedIds] = useState<Set<string>>(new Set());
  const [busyId, setBusyId] = useState<string | null>(null);
  const router = useRouter();

  useEffect(() => {
    Promise.all([apiFetch("/api/agents/templates"), apiFetch("/api/agents").catch(() => ({ agents: [] }))]).then(([t, a]) => {
      setTemplates(t.templates || []);
      setDeployedIds(new Set((a.agents || []).map((x: any) => x.template_id).filter(Boolean)));
    });
  }, []);

  const handleDeploy = async (templateId: string) => {
    setBusyId(templateId);
    try {
      await apiFetch(`/api/agents/templates/${templateId}/deploy`, { method: "POST" });
      setDeployedIds((prev) => new Set(prev).add(templateId));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <AppShell>
      <PageHeader
        title="Agent Marketplace"
        description="Deploy battle-tested specialist agent blueprints into your workspace in one click. Customize models, prompts, and plugins anytime in Agent Studio."
        actions={
          <Button variant="secondary" size="sm" onClick={() => router.push("/agents")}>
            View My Roster
          </Button>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {templates.map((tpl) => {
          const isDeployed = deployedIds.has(tpl.template_id);
          return (
            <div key={tpl.template_id} className="surface-card surface-card-hover rounded-xl p-5 flex flex-col">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="h-9 w-9 rounded-lg bg-white/[0.04] border border-white/[0.08] flex items-center justify-center text-zinc-200">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-zinc-100">{tpl.name}</h3>
                    <div className="text-[11px] font-mono text-sky-400">{tpl.role}</div>
                  </div>
                </div>
                <span className="text-[10.5px] font-mono text-zinc-500 border border-white/[0.08] rounded px-1.5 py-0.5">
                  {tpl.reasoning_level}
                </span>
              </div>

              <p className="mt-3 text-xs text-zinc-400 leading-relaxed flex-1">{tpl.description}</p>

              <div className="mt-3 flex flex-wrap gap-1">
                {(tpl.capabilities || []).map((c: string) => (
                  <span key={c} className="text-[10.5px] px-2 py-0.5 rounded bg-white/[0.04] text-zinc-400">
                    {c}
                  </span>
                ))}
              </div>

              <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-between">
                <div className="text-[11px] text-zinc-500">{tpl.enabled_plugins?.length || 0} default plugins</div>
                <Button
                  size="sm"
                  variant={isDeployed ? "secondary" : "primary"}
                  disabled={busyId === tpl.template_id}
                  onClick={() => handleDeploy(tpl.template_id)}
                >
                  {isDeployed ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" />
                      Deploy Another
                    </>
                  ) : (
                    <>
                      <Plus className="h-3.5 w-3.5" />
                      {busyId === tpl.template_id ? "Deploying..." : "Deploy Agent"}
                    </>
                  )}
                </Button>
              </div>
            </div>
          );
        })}
      </div>
    </AppShell>
  );
}
