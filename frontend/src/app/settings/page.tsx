"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, ExternalLink, KeyRound, Lock, RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, Input, PageHeader, Select, StatusBadge } from "@/components/ui";
import { apiFetch } from "@/lib/api";

function SettingsInner() {
  const params = useSearchParams();
  const isWelcome = params.get("welcome") === "1";

  const [providers, setProviders] = useState<any[]>([]);
  const [drafts, setDrafts] = useState<Record<string, { api_key?: string; base_url?: string; default_model?: string; priority?: number }>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Record<string, { ok: boolean; msg: string }>>({});

  const loadProviders = async () => {
    const data = await apiFetch("/api/providers");
    setProviders(data.providers || []);
  };

  useEffect(() => {
    loadProviders();
  }, []);

  const setDraft = (pid: string, patch: any) => {
    setDrafts((prev) => ({ ...prev, [pid]: { ...(prev[pid] || {}), ...patch } }));
  };

  const saveProvider = async (p: any) => {
    const d = drafts[p.provider_id] || {};
    setBusyId(`save-${p.provider_id}`);
    try {
      const res = await apiFetch(`/api/providers/${p.provider_id}`, {
        method: "PUT",
        body: JSON.stringify({
          api_key: d.api_key !== undefined && d.api_key !== "" ? d.api_key : undefined,
          base_url: d.base_url ?? p.base_url,
          default_model: d.default_model ?? p.default_model,
          priority: d.priority ?? p.priority,
        }),
      });
      setDrafts((prev) => ({ ...prev, [p.provider_id]: { ...(prev[p.provider_id] || {}), api_key: "" } }));
      setFeedback((prev) => ({ ...prev, [p.provider_id]: { ok: true, msg: res.message } }));
      await loadProviders();
    } catch (err: any) {
      setFeedback((prev) => ({ ...prev, [p.provider_id]: { ok: false, msg: err.message } }));
    } finally {
      setBusyId(null);
    }
  };

  const verifyProvider = async (pid: string) => {
    setBusyId(`verify-${pid}`);
    try {
      const res = await apiFetch(`/api/providers/${pid}/verify`, { method: "POST" });
      setFeedback((prev) => ({ ...prev, [pid]: { ok: res.healthy, msg: res.message } }));
      await loadProviders();
    } catch (err: any) {
      setFeedback((prev) => ({ ...prev, [pid]: { ok: false, msg: err.message } }));
    } finally {
      setBusyId(null);
    }
  };

  const removeProvider = async (pid: string) => {
    if (!confirm(`Remove stored credentials for ${pid}?`)) return;
    await apiFetch(`/api/providers/${pid}`, { method: "DELETE" });
    setFeedback((prev) => ({ ...prev, [pid]: { ok: true, msg: "Credentials removed from vault." } }));
    await loadProviders();
  };

  return (
    <AppShell>
      <PageHeader
        title="Settings & AI Provider Vault"
        description="Connect Google Gemini, OpenAI, Anthropic Claude, OpenRouter, or local Ollama models. Credentials are encrypted at rest with Fernet and never returned to the frontend."
      />

      {isWelcome ? (
        <div className="mb-6 rounded-xl border border-sky-500/30 bg-sky-500/[0.07] p-4 text-xs text-sky-100 flex items-start gap-3">
          <CheckCircle2 className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <div className="font-medium text-sm">Welcome to SWARM Studio — workspace provisioned!</div>
            <p className="text-zinc-300 mt-0.5">
              Start by pasting your <strong className="text-white">Google Gemini API key</strong> below, click Save Key, then click <strong className="text-white">Verify Connection</strong>. Your 3 starter specialist agents are ready in the Task Command Center.
            </p>
          </div>
        </div>
      ) : null}

      <div className="mb-5 rounded-lg border border-white/[0.07] bg-white/[0.02] px-4 py-2.5 flex items-center gap-2.5 text-xs text-zinc-400">
        <Lock className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
        <span>
          <strong className="text-zinc-200">Configured vs. Verified:</strong> Saving a key marks a provider <span className="text-amber-300">Configured</span>. Only a live API health check & model discovery promotes it to <span className="text-emerald-300">Verified</span>.
        </span>
      </div>

      <div className="space-y-4">
        {providers.map((p) => {
          const d = drafts[p.provider_id] || {};
          const fb = feedback[p.provider_id];
          const models = p.models?.length ? p.models : p.catalog_models || [];
          return (
            <div key={p.provider_id} className="surface-card rounded-xl p-5">
              <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h3 className="text-[15px] font-semibold text-zinc-100">{p.display_name}</h3>
                    <StatusBadge status={p.status} />
                    {p.last_latency_ms ? <span className="font-mono text-[11px] text-zinc-400">{p.last_latency_ms}ms</span> : null}
                    {p.key_fingerprint ? (
                      <span className="font-mono text-[11px] text-zinc-500 bg-white/[0.04] px-2 py-0.5 rounded">{p.key_fingerprint}</span>
                    ) : null}
                  </div>
                  <p className="text-xs text-zinc-400 mt-1">{p.description}</p>
                </div>
                <a
                  href={p.docs_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[11px] text-zinc-400 hover:text-sky-400 inline-flex items-center gap-1 shrink-0"
                >
                  API Docs <ExternalLink className="h-3 w-3" />
                </a>
              </div>

              <div className="mt-4 grid grid-cols-1 md:grid-cols-12 gap-3">
                {p.requires_api_key ? (
                  <div className="md:col-span-5">
                    <label className="block text-[11px] text-zinc-400 mb-1 flex items-center gap-1">
                      <KeyRound className="h-3 w-3" /> API Key ({p.key_env_var})
                    </label>
                    <Input
                      type="password"
                      placeholder={p.has_key ? "Stored securely — enter new key to replace" : `Paste your ${p.display_name} API key`}
                      value={d.api_key ?? ""}
                      onChange={(e) => setDraft(p.provider_id, { api_key: e.target.value })}
                    />
                  </div>
                ) : (
                  <div className="md:col-span-5">
                    <label className="block text-[11px] text-zinc-400 mb-1">Ollama Base URL</label>
                    <Input
                      value={d.base_url ?? p.base_url}
                      onChange={(e) => setDraft(p.provider_id, { base_url: e.target.value })}
                      placeholder="http://localhost:11434"
                    />
                  </div>
                )}

                <div className="md:col-span-4">
                  <label className="block text-[11px] text-zinc-400 mb-1">Default Model ({models.length} available)</label>
                  <Select
                    className="w-full"
                    value={d.default_model ?? p.default_model}
                    onChange={(e) => setDraft(p.provider_id, { default_model: e.target.value })}
                  >
                    {models.map((m: any) => (
                      <option key={m.id} value={m.id}>
                        {m.name || m.id}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="md:col-span-3">
                  <label className="block text-[11px] text-zinc-400 mb-1">Fallback Priority (1 = highest)</label>
                  <Input
                    type="number"
                    min={1}
                    max={100}
                    className="font-mono"
                    value={d.priority ?? p.priority}
                    onChange={(e) => setDraft(p.provider_id, { priority: Number(e.target.value) })}
                  />
                </div>
              </div>

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                <div className="text-xs">
                  {fb ? (
                    <span className={fb.ok ? "text-emerald-300" : "text-rose-300"}>{fb.msg}</span>
                  ) : p.last_error ? (
                    <span className="text-rose-300/90">{p.last_error}</span>
                  ) : null}
                </div>
                <div className="flex items-center gap-2">
                  {p.has_key ? (
                    <Button variant="ghost" size="sm" onClick={() => removeProvider(p.provider_id)}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  ) : null}
                  <Button variant="secondary" size="sm" disabled={busyId === `save-${p.provider_id}`} onClick={() => saveProvider(p)}>
                    {busyId === `save-${p.provider_id}` ? "Saving..." : "Save Configuration"}
                  </Button>
                  <Button size="sm" disabled={busyId === `verify-${p.provider_id}`} onClick={() => verifyProvider(p.provider_id)}>
                    {busyId === `verify-${p.provider_id}` ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5" />}
                    Verify & Discover Models
                  </Button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </AppShell>
  );
}

export default function SettingsPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#09090b]" />}>
      <SettingsInner />
    </Suspense>
  );
}
