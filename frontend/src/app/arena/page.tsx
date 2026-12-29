"use client";

import React, { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Award, Gavel, Plus, Swords, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, PageHeader, Select, StatusBadge, Textarea, cn } from "@/components/ui";
import { apiFetch, formatCost, formatDuration, formatTokens } from "@/lib/api";

export default function ArenaPage() {
  const [providers, setProviders] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [activeRun, setActiveRun] = useState<any | null>(null);
  const [prompt, setPrompt] = useState("");
  const [targets, setTargets] = useState<{ provider_id: string; model: string }[]>([
    { provider_id: "gemini", model: "gemini-2.5-flash" },
    { provider_id: "gemini", model: "gemini-2.5-pro" },
  ]);
  const [running, setRunning] = useState(false);
  const [judging, setJudging] = useState(false);
  const [error, setError] = useState("");

  const loadAll = async () => {
    const [p, r] = await Promise.all([apiFetch("/api/providers"), apiFetch("/api/arena")]);
    setProviders(p.providers || []);
    setRuns(r.runs || []);
    if (!activeRun && r.runs?.length) setActiveRun(r.runs[0]);
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!activeRun || activeRun.status !== "running") return;
    const t = setInterval(async () => {
      const updated = await apiFetch(`/api/arena/${activeRun.id}`);
      setActiveRun(updated);
      if (updated.status !== "running") loadAll();
    }, 2000);
    return () => clearInterval(t);
  }, [activeRun?.id, activeRun?.status]);

  const startArena = async () => {
    setError("");
    if (prompt.trim().length < 5) {
      setError("Enter a prompt to benchmark across models.");
      return;
    }
    setRunning(true);
    try {
      const created = await apiFetch("/api/arena", {
        method: "POST",
        body: JSON.stringify({ prompt, targets }),
      });
      const detail = await apiFetch(`/api/arena/${created.id}`);
      setActiveRun(detail);
      loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const pickWinner = async (resultId: string) => {
    if (!activeRun) return;
    const updated = await apiFetch(`/api/arena/${activeRun.id}/vote`, {
      method: "POST",
      body: JSON.stringify({ winner_result_id: resultId }),
    });
    setActiveRun(updated);
    loadAll();
  };

  const runJudge = async () => {
    if (!activeRun) return;
    setJudging(true);
    setError("");
    try {
      const updated = await apiFetch(`/api/arena/${activeRun.id}/judge`, { method: "POST" });
      setActiveRun(updated);
      loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setJudging(false);
    }
  };

  return (
    <AppShell>
      <PageHeader
        title="Model Arena"
        description="Run the exact same prompt across multiple AI models side by side. Compare quality, speed, tokens, and cost — then pick a winner or invoke the Judge Agent."
      />

      <div className="surface-card rounded-2xl p-5 mb-6 space-y-4">
        <Textarea
          rows={3}
          placeholder="Enter a prompt to pit models against each other (e.g. Compare RAG vs long-context prompting for legal document Q&A with cost math)..."
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
        />

        <div className="space-y-2">
          <div className="text-[11px] uppercase tracking-wider text-zinc-500">Contending Models</div>
          <div className="flex flex-wrap gap-2">
            {targets.map((t, idx) => {
              const pObj = providers.find((p) => p.provider_id === t.provider_id);
              const models = pObj?.models || pObj?.catalog_models || [];
              return (
                <div key={idx} className="flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-[#0c0c0f] p-1.5">
                  <Select
                    className="h-7 text-xs border-0 bg-transparent"
                    value={t.provider_id}
                    onChange={(e) => {
                      const nextP = providers.find((x) => x.provider_id === e.target.value);
                      const nextM = nextP?.default_model || "";
                      setTargets((prev) => prev.map((x, i) => (i === idx ? { provider_id: e.target.value, model: nextM } : x)));
                    }}
                  >
                    {providers.map((p) => (
                      <option key={p.provider_id} value={p.provider_id}>{p.display_name}</option>
                    ))}
                  </Select>
                  <Select
                    className="h-7 text-xs border-0 bg-transparent max-w-[180px]"
                    value={t.model}
                    onChange={(e) => setTargets((prev) => prev.map((x, i) => (i === idx ? { ...x, model: e.target.value } : x)))}
                  >
                    {models.map((m: any) => (
                      <option key={m.id} value={m.id}>{m.name || m.id}</option>
                    ))}
                  </Select>
                  {targets.length > 2 ? (
                    <button onClick={() => setTargets((p) => p.filter((_, i) => i !== idx))} className="text-zinc-500 hover:text-rose-300 px-1">
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  ) : null}
                </div>
              );
            })}
            {targets.length < 4 ? (
              <Button variant="secondary" size="sm" onClick={() => setTargets((p) => [...p, { provider_id: providers[0]?.provider_id || "gemini", model: providers[0]?.default_model || "gemini-2.5-flash" }])}>
                <Plus className="h-3.5 w-3.5" /> Add Model
              </Button>
            ) : null}
          </div>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-white/[0.06]">
          <span className="text-xs text-rose-300">{error}</span>
          <Button onClick={startArena} disabled={running}>
            <Swords className="h-3.5 w-3.5" />
            {running ? "Running Shootout..." : "Run Arena Comparison"}
          </Button>
        </div>
      </div>

      {runs.length > 0 ? (
        <div className="mb-4 flex items-center gap-2 overflow-x-auto pb-1">
          <span className="text-[11px] uppercase tracking-wider text-zinc-500 shrink-0">History:</span>
          {runs.slice(0, 8).map((r) => (
            <button
              key={r.id}
              onClick={() => setActiveRun(r)}
              className={cn(
                "px-2.5 py-1 rounded-md text-xs border shrink-0 max-w-[220px] truncate transition cursor-pointer",
                activeRun?.id === r.id ? "border-sky-400/50 bg-sky-500/10 text-zinc-100" : "border-white/[0.08] text-zinc-400 hover:text-zinc-200"
              )}
            >
              {r.prompt}
            </button>
          ))}
        </div>
      ) : null}

      {activeRun ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <h2 className="text-sm font-semibold text-zinc-100">Active Comparison</h2>
              <StatusBadge status={activeRun.status} />
            </div>
            {activeRun.status === "completed" && activeRun.results?.length >= 2 ? (
              <Button variant="secondary" size="sm" onClick={runJudge} disabled={judging}>
                <Gavel className="h-3.5 w-3.5" />
                {judging ? "Judge Evaluating..." : "Send to Judge Agent"}
              </Button>
            ) : null}
          </div>

          {activeRun.judge_summary ? (
            <div className="rounded-xl border border-sky-500/25 bg-sky-500/[0.05] p-4 text-xs text-zinc-200">
              <div className="font-semibold text-sky-300 mb-1 flex items-center gap-1.5">
                <Gavel className="h-3.5 w-3.5" /> Judge Verdict ({activeRun.judge_provider_model})
              </div>
              <p className="leading-relaxed text-zinc-300">{activeRun.judge_summary}</p>
            </div>
          ) : null}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {(activeRun.results || []).map((r: any) => {
              const isWinner = activeRun.winner_result_id === r.id;
              return (
                <div
                  key={r.id}
                  className={cn(
                    "surface-card rounded-xl p-5 flex flex-col",
                    isWinner && "ring-1 ring-emerald-400/50 border-emerald-500/35"
                  )}
                >
                  <div className="flex items-start justify-between gap-2 pb-3 border-b border-white/[0.07]">
                    <div>
                      <div className="text-sm font-semibold text-zinc-100 font-mono">{r.provider_id}:{r.model}</div>
                      <div className="mt-1 flex items-center gap-3 text-[11px] font-mono text-zinc-400">
                        <span>{formatDuration(r.latency_ms)}</span>
                        <span>{formatTokens((r.prompt_tokens || 0) + (r.completion_tokens || 0))} tok</span>
                        <span>{formatCost(r.estimated_cost_usd)}</span>
                      </div>
                    </div>
                    <Button size="sm" variant={isWinner ? "primary" : "secondary"} onClick={() => pickWinner(r.id)} disabled={r.status !== "completed"}>
                      <Award className="h-3.5 w-3.5" />
                      {isWinner ? "Winner" : "Pick Winner"}
                    </Button>
                  </div>

                  {r.score_overall != null ? (
                    <div className="mt-2.5 flex gap-3 text-[11px] font-mono text-sky-300">
                      <span>Overall: {r.score_overall}/10</span>
                      <span>Accuracy: {r.score_accuracy}/10</span>
                      <span>Usefulness: {r.score_usefulness}/10</span>
                    </div>
                  ) : null}

                  <div className="mt-3 flex-1 max-h-[380px] overflow-y-auto">
                    {r.error_message ? (
                      <div className="text-xs text-rose-300">{r.error_message}</div>
                    ) : r.output ? (
                      <div className="swarm-prose text-xs"><ReactMarkdown remarkPlugins={[remarkGfm]}>{r.output}</ReactMarkdown></div>
                    ) : (
                      <div className="text-xs text-zinc-500 py-8 text-center">Generating response...</div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      ) : null}
    </AppShell>
  );
}
