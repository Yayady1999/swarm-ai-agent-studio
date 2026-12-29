"use client";

import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Download,
  FileUp,
  Layers,
  MessageSquare,
  Paperclip,
  Play,
  RotateCcw,
  ShieldCheck,
  Square,
  Users,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, Input, PageHeader, Select, StatusBadge, Textarea, cn } from "@/components/ui";
import { apiFetch, formatCost, formatDuration, formatTokens, getWsUrl } from "@/lib/api";

const MODES = [
  { id: "auto", label: "Auto Swarm", desc: "SWARM selects optimal mode" },
  { id: "solo", label: "Solo", desc: "One specialized agent" },
  { id: "parallel", label: "Parallel", desc: "Independent concurrent subtasks" },
  { id: "collaborative", label: "Collaborative", desc: "Sequential handoffs & building" },
  { id: "debate", label: "Debate", desc: "Proposals + Judge verdict" },
  { id: "hierarchical", label: "Hierarchical", desc: "Manager delegates to specialists" },
];

const EXAMPLE_PROMPTS = [
  "Research the top five AI agent frameworks, compare their architecture, evaluate their pricing and produce a recommendation report.",
  "Debate whether our early-stage SaaS should build on a modular monolith vs microservices for our multi-agent orchestration backend.",
  "Create a comprehensive go-to-market launch plan and security threat checklist for an enterprise AI developer tool.",
];

function TaskCommandInner() {
  const searchParams = useSearchParams();
  const initialId = searchParams.get("id");

  const [prompt, setPrompt] = useState("");
  const [mode, setMode] = useState("auto");
  const [modelPref, setModelPref] = useState("auto");
  const [budget, setBudget] = useState("2.50");
  const [deadline, setDeadline] = useState("300");
  const [agents, setAgents] = useState<any[]>([]);
  const [selectedAgents, setSelectedAgents] = useState<string[]>([]);
  const [attachments, setAttachments] = useState<any[]>([]);
  const [providers, setProviders] = useState<any[]>([]);
  const [overrideProvider, setOverrideProvider] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const [activeTask, setActiveTask] = useState<any>(null);
  const [recentTasks, setRecentTasks] = useState<any[]>([]);
  const [liveEvents, setLiveEvents] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<"deliverable" | "agents" | "disagreement" | "messages" | "events">("deliverable");
  const wsRef = useRef<WebSocket | null>(null);

  const loadTask = useCallback(async (id: string) => {
    try {
      const detail = await apiFetch(`/api/tasks/${id}`);
      setActiveTask(detail);
      setLiveEvents(detail.events || []);
    } catch {
      /* ignore */
    }
  }, []);

  const refreshSidebarData = useCallback(async () => {
    const [a, p, t] = await Promise.all([
      apiFetch("/api/agents").catch(() => ({ agents: [] })),
      apiFetch("/api/providers").catch(() => ({ providers: [] })),
      apiFetch("/api/tasks?limit=12").catch(() => ({ tasks: [] })),
    ]);
    setAgents(a.agents || []);
    setProviders(p.providers || []);
    setRecentTasks(t.tasks || []);
  }, []);

  useEffect(() => {
    refreshSidebarData();
    if (initialId) loadTask(initialId);
  }, [initialId, loadTask, refreshSidebarData]);

  // WebSocket live updates + polling safety net
  useEffect(() => {
    if (!activeTask?.id) return;
    const isTerminal = ["completed", "failed", "cancelled"].includes(activeTask.status);
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (isTerminal) return;

    try {
      const ws = new WebSocket(getWsUrl(`/ws/tasks/${activeTask.id}`));
      wsRef.current = ws;
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          setLiveEvents((prev) => [...prev.slice(-80), { ...msg, id: Math.random().toString(36).slice(2) }]);
          loadTask(activeTask.id);
        } catch {}
      };
    } catch {}

    const poll = setInterval(() => loadTask(activeTask.id), 2500);
    return () => {
      clearInterval(poll);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [activeTask?.id, activeTask?.status, loadTask]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await apiFetch("/api/tasks/upload", { method: "POST", body: form });
      setAttachments((prev) => [...prev, res]);
    } catch (err: any) {
      setError(err.message);
    } finally {
      e.target.value = "";
    }
  };

  const toggleAgent = (id: string) => {
    setSelectedAgents((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleStart = async () => {
    setError("");
    if (prompt.trim().length < 5) {
      setError("Describe the task you want your AI workforce to accomplish.");
      return;
    }
    setSubmitting(true);
    try {
      const created = await apiFetch("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          prompt,
          mode,
          model_preference: modelPref,
          override_provider_id: overrideProvider || null,
          assigned_agent_ids: selectedAgents,
          attachments,
          budget_limit_usd: Number(budget) || 2.5,
          deadline_seconds: Number(deadline) || 300,
        }),
      });
      setActiveTask(created);
      setLiveEvents([]);
      setActiveTab("agents");
      refreshSidebarData();
      setTimeout(() => loadTask(created.id), 500);
    } catch (err: any) {
      setError(err.message || "Failed to start task.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async () => {
    if (!activeTask) return;
    await apiFetch(`/api/tasks/${activeTask.id}/cancel`, { method: "POST" });
    loadTask(activeTask.id);
  };

  const handleRetry = async () => {
    if (!activeTask) return;
    const cloned = await apiFetch(`/api/tasks/${activeTask.id}/retry`, { method: "POST" });
    setActiveTask(cloned);
    setLiveEvents([]);
    setActiveTab("agents");
    refreshSidebarData();
  };

  const handleExport = async (fmt: "markdown" | "json") => {
    if (!activeTask) return;
    const content = await apiFetch<string>(`/api/tasks/${activeTask.id}/export?format=${fmt}`);
    const blob = new Blob([typeof content === "string" ? content : JSON.stringify(content, null, 2)], {
      type: fmt === "json" ? "application/json" : "text/markdown",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `swarm-task-${activeTask.id.slice(0, 8)}.${fmt === "json" ? "json" : "md"}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const hasConnectedProvider = providers.some((p) => p.has_key || p.status === "verified" || p.status === "configured");
  const cm = activeTask?.confidence_map || {};

  return (
    <AppShell>
      <PageHeader
        title="Task Command Center"
        description="Describe the outcome you want. SWARM decomposes the task, routes optimal models, coordinates specialized agents in real time, and audits disagreements."
      />

      {!hasConnectedProvider ? (
        <div className="mb-5 rounded-lg border border-amber-500/25 bg-amber-500/[0.06] px-4 py-3 text-xs text-amber-200 flex items-center justify-between gap-3">
          <span>No AI provider connected yet — connect a Gemini, OpenAI, Anthropic, OpenRouter, or Ollama key before executing real swarm tasks.</span>
          <Link href="/settings" className="text-amber-300 font-medium underline shrink-0">
            Configure Provider →
          </Link>
        </div>
      ) : null}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left: Composer + Live Execution */}
        <div className="xl:col-span-9 space-y-5">
          {/* Task Prompt Composer */}
          <div className="surface-card rounded-2xl p-5">
            <label className="text-xs font-medium text-zinc-300 flex items-center justify-between mb-2">
              <span>What would you like your AI workforce to accomplish?</span>
              <span className="text-zinc-500 font-normal">Supports attachments, multi-agent critique & live streaming</span>
            </label>
            <Textarea
              rows={4}
              placeholder="e.g. Research the top five AI agent frameworks, compare their architecture, evaluate their pricing and produce a recommendation report."
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              className="text-[14px] leading-relaxed bg-[#0a0a0d]"
            />

            {/* Quick sample prompts */}
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {EXAMPLE_PROMPTS.map((ex, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setPrompt(ex)}
                  className="text-[11px] text-zinc-400 hover:text-zinc-200 border border-white/[0.07] hover:border-white/[0.15] rounded-md px-2 py-1 transition max-w-[260px] truncate"
                >
                  Example {idx + 1}: {ex}
                </button>
              ))}
            </div>

            {/* Mode selector */}
            <div className="mt-4">
              <div className="text-[11px] uppercase tracking-wider text-zinc-500 font-medium mb-2">Orchestration Mode</div>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                {MODES.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setMode(m.id)}
                    className={cn(
                      "rounded-lg border p-2 text-left transition cursor-pointer",
                      mode === m.id
                        ? "border-sky-400/50 bg-sky-500/10 text-zinc-100"
                        : "border-white/[0.08] bg-white/[0.015] text-zinc-400 hover:border-white/[0.16] hover:text-zinc-200"
                    )}
                  >
                    <div className="text-xs font-medium">{m.label}</div>
                    <div className="text-[10px] text-zinc-500 leading-tight mt-0.5">{m.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            {/* Controls Row */}
            <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <label className="block text-[11px] text-zinc-500 mb-1">Model Router Preference</label>
                <Select className="w-full h-8 text-xs" value={modelPref} onChange={(e) => setModelPref(e.target.value)}>
                  <option value="auto">Auto (Balanced)</option>
                  <option value="fast">Fast & Economical</option>
                  <option value="quality">Max Quality / Reasoning</option>
                  <option value="local">Local (Ollama First)</option>
                </Select>
              </div>
              <div>
                <label className="block text-[11px] text-zinc-500 mb-1">Provider Override</label>
                <Select className="w-full h-8 text-xs" value={overrideProvider} onChange={(e) => setOverrideProvider(e.target.value)}>
                  <option value="">Intelligent Auto-Route</option>
                  {providers.map((p) => (
                    <option key={p.provider_id} value={p.provider_id}>
                      {p.display_name} ({p.status})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="block text-[11px] text-zinc-500 mb-1">Budget Cap (USD)</label>
                <Input type="number" step="0.1" min="0.05" className="h-8 text-xs font-mono" value={budget} onChange={(e) => setBudget(e.target.value)} />
              </div>
              <div>
                <label className="block text-[11px] text-zinc-500 mb-1">Deadline (sec)</label>
                <Input type="number" min="30" max="1800" className="h-8 text-xs font-mono" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
              </div>
            </div>

            {/* Agent assignment override chips */}
            {agents.length > 0 ? (
              <div className="mt-4">
                <div className="text-[11px] text-zinc-500 mb-1.5 flex items-center gap-1.5">
                  <Users className="h-3 w-3" />
                  Assign Specific Agents (optional — leave unselected for automatic roster selection)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {agents.map((a) => {
                    const active = selectedAgents.includes(a.id);
                    return (
                      <button
                        key={a.id}
                        type="button"
                        onClick={() => toggleAgent(a.id)}
                        className={cn(
                          "px-2.5 py-1 rounded-full border text-[11.5px] transition cursor-pointer flex items-center gap-1.5",
                          active
                            ? "border-sky-400/50 bg-sky-500/15 text-sky-200"
                            : "border-white/[0.08] bg-white/[0.02] text-zinc-400 hover:text-zinc-200"
                        )}
                      >
                        <Bot className="h-3 w-3" />
                        {a.name}
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {/* Attachments & Submit */}
            <div className="mt-5 pt-4 border-t border-white/[0.07] flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <label className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg border border-white/[0.1] bg-white/[0.03] hover:bg-white/[0.07] text-xs text-zinc-300 cursor-pointer transition">
                  <FileUp className="h-3.5 w-3.5" />
                  Attach file
                  <input type="file" className="hidden" onChange={handleUpload} accept=".txt,.md,.csv,.json,.yaml,.pdf,.html,.log,.py,.ts,.js" />
                </label>
                {attachments.map((att, i) => (
                  <span key={i} className="inline-flex items-center gap-1 rounded-md border border-white/[0.1] bg-white/[0.04] px-2 py-1 text-[11px] text-zinc-300">
                    <Paperclip className="h-3 w-3 text-zinc-500" />
                    {att.filename}
                    <button onClick={() => setAttachments((p) => p.filter((_, idx) => idx !== i))} className="text-zinc-500 hover:text-rose-300">
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
              <Button onClick={handleStart} disabled={submitting} size="lg">
                <Play className="h-3.5 w-3.5" />
                {submitting ? "Dispatching Swarm..." : "Start Task"}
              </Button>
            </div>
            {error ? <div className="mt-3 text-xs text-rose-300 bg-rose-500/10 border border-rose-500/25 rounded-lg px-3 py-2">{error}</div> : null}
          </div>

          {/* Live Execution Panel */}
          {activeTask ? (
            <div className="surface-card rounded-2xl overflow-hidden">
              <div className="px-5 py-4 border-b border-white/[0.07] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="text-sm font-semibold text-zinc-100 truncate">{activeTask.title}</h2>
                    <StatusBadge status={activeTask.status} />
                    <span className="font-mono text-[10.5px] uppercase tracking-wider px-2 py-0.5 rounded bg-white/[0.05] text-zinc-300">
                      {activeTask.resolved_mode || activeTask.mode}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-4 text-[11.5px] font-mono text-zinc-400">
                    <span>{formatTokens(activeTask.total_tokens)} tokens</span>
                    <span>{formatCost(activeTask.estimated_cost_usd)}</span>
                    <span>{formatDuration(activeTask.duration_ms)}</span>
                    {activeTask.retry_count ? <span>{activeTask.retry_count} retries</span> : null}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {!["completed", "failed", "cancelled"].includes(activeTask.status) ? (
                    <Button variant="danger" size="sm" onClick={handleCancel}>
                      <Square className="h-3 w-3" />
                      Cancel
                    </Button>
                  ) : (
                    <>
                      <Button variant="secondary" size="sm" onClick={handleRetry}>
                        <RotateCcw className="h-3 w-3" />
                        Re-run
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => handleExport("markdown")}>
                        <Download className="h-3 w-3" />
                        Export MD
                      </Button>
                    </>
                  )}
                </div>
              </div>

              {activeTask.error_message ? (
                <div className="mx-5 mt-4 rounded-lg border border-rose-500/25 bg-rose-500/10 p-3 text-xs text-rose-200 flex items-start gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{activeTask.error_message}</span>
                </div>
              ) : null}

              {/* Tabs */}
              <div className="px-5 pt-3 border-b border-white/[0.07] flex items-center gap-5 overflow-x-auto text-xs">
                {[
                  { id: "deliverable", label: "Final Deliverable" },
                  { id: "agents", label: `Agents (${activeTask.subtasks?.length || 0})` },
                  { id: "disagreement", label: "Confidence & Disagreement Map" },
                  { id: "messages", label: `Messages (${activeTask.messages?.length || 0})` },
                  { id: "events", label: `Live Stream (${liveEvents.length})` },
                ].map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setActiveTab(t.id as any)}
                    className={cn(
                      "pb-2.5 border-b-2 whitespace-nowrap transition cursor-pointer",
                      activeTab === t.id ? "border-sky-400 text-zinc-100 font-medium" : "border-transparent text-zinc-400 hover:text-zinc-200"
                    )}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <div className="p-5">
                {activeTab === "deliverable" ? (
                  activeTask.final_output ? (
                    <div className="swarm-prose">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{activeTask.final_output}</ReactMarkdown>
                    </div>
                  ) : (
                    <div className="text-xs text-zinc-500 py-8 text-center">
                      {["completed", "failed", "cancelled"].includes(activeTask.status)
                        ? "No final deliverable was produced."
                        : "Agents are actively collaborating. Switch to the Agents or Live Stream tab to watch progress."}
                    </div>
                  )
                ) : null}

                {activeTab === "agents" ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                    {(activeTask.subtasks || []).map((st: any) => (
                      <div key={st.id} className="rounded-xl border border-white/[0.08] bg-[#0c0c0f] p-4 flex flex-col">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="text-[13px] font-medium text-zinc-100">{st.agent_name}</span>
                              <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-white/[0.05] text-zinc-400">{st.stage}</span>
                            </div>
                            <div className="text-xs text-zinc-400 mt-0.5">{st.title}</div>
                          </div>
                          <StatusBadge status={st.status} />
                        </div>
                        <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[10.5px] font-mono text-zinc-500">
                          {st.provider_id ? <span className="text-zinc-300">{st.provider_id}:{st.model}</span> : null}
                          <span>{formatTokens((st.prompt_tokens || 0) + (st.completion_tokens || 0))} tok</span>
                          <span>{formatCost(st.estimated_cost_usd)}</span>
                          <span>{formatDuration(st.latency_ms)}</span>
                        </div>
                        {st.routing_reason ? (
                          <div className="mt-2 text-[10.5px] text-zinc-500 italic">{st.routing_reason}</div>
                        ) : null}
                        {st.tool_calls?.length ? (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {st.tool_calls.map((tc: any, i: number) => (
                              <span key={i} className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-sky-500/10 text-sky-300 border border-sky-500/20">
                                {tc.plugin}.{tc.tool}
                              </span>
                            ))}
                          </div>
                        ) : null}
                        {st.output ? (
                          <div className="mt-3 pt-3 border-t border-white/[0.06] text-xs text-zinc-300 max-h-56 overflow-y-auto whitespace-pre-wrap leading-relaxed">
                            {st.output}
                          </div>
                        ) : st.error_message ? (
                          <div className="mt-3 text-xs text-rose-300">{st.error_message}</div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ) : null}

                {activeTab === "disagreement" ? (
                  <div className="space-y-4">
                    <div className="rounded-lg border border-white/[0.08] bg-white/[0.02] p-3.5 text-xs text-zinc-400 flex items-center gap-2.5">
                      <ShieldCheck className="h-4 w-4 text-sky-400 shrink-0" />
                      <span>
                        Self-reported confidence is <strong className="text-zinc-200">never</strong> treated as verified accuracy. This map reflects independent critic audit findings and evidence status.
                      </span>
                    </div>
                    {cm.overall_assessment ? (
                      <>
                        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                          <div className="rounded-lg border border-white/[0.08] bg-[#0c0c0f] p-3">
                            <div className="text-zinc-500">Consensus Level</div>
                            <div className="mt-1 font-mono text-sm text-zinc-100 uppercase">{cm.consensus_level || "unknown"}</div>
                          </div>
                          <div className="rounded-lg border border-white/[0.08] bg-[#0c0c0f] p-3">
                            <div className="text-zinc-500">Evidence Status</div>
                            <div className="mt-1 font-mono text-sm text-zinc-100 uppercase">{cm.evidence_status || "unverified"}</div>
                          </div>
                          <div className="rounded-lg border border-white/[0.08] bg-[#0c0c0f] p-3">
                            <div className="text-zinc-500">Disagreements Flagged</div>
                            <div className="mt-1 font-mono text-sm text-amber-300">{cm.disagreements?.length || 0}</div>
                          </div>
                        </div>
                        <p className="text-xs text-zinc-300 leading-relaxed">{cm.overall_assessment}</p>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/[0.04] p-4">
                            <h4 className="text-xs font-semibold text-emerald-300 flex items-center gap-1.5 mb-2">
                              <CheckCircle2 className="h-3.5 w-3.5" /> Agreements
                            </h4>
                            <ul className="space-y-1.5 text-xs text-zinc-300">
                              {(cm.agreements || []).map((g: string, i: number) => <li key={i}>• {g}</li>)}
                              {!cm.agreements?.length ? <li className="text-zinc-500">None logged.</li> : null}
                            </ul>
                          </div>
                          <div className="rounded-xl border border-rose-500/20 bg-rose-500/[0.04] p-4">
                            <h4 className="text-xs font-semibold text-rose-300 flex items-center gap-1.5 mb-2">
                              <AlertTriangle className="h-3.5 w-3.5" /> Disagreements & Unsupported Claims
                            </h4>
                            <ul className="space-y-2 text-xs text-zinc-300">
                              {(cm.disagreements || []).map((d: any, i: number) => (
                                <li key={i}>
                                  <div className="font-medium text-zinc-100">{d.topic}</div>
                                  <div className="text-zinc-400">{d.resolution}</div>
                                </li>
                              ))}
                              {(cm.unsupported_claims || []).map((u: any, i: number) => (
                                <li key={`u-${i}`} className="text-amber-200/90">
                                  ⚠ [{u.agent}] {u.claim} — <span className="text-zinc-400">{u.reason}</span>
                                </li>
                              ))}
                              {!cm.disagreements?.length && !cm.unsupported_claims?.length ? (
                                <li className="text-zinc-500">No major contradictions detected.</li>
                              ) : null}
                            </ul>
                          </div>
                        </div>
                      </>
                    ) : (
                      <div className="text-xs text-zinc-500 py-6 text-center">
                        The Confidence & Disagreement Map populates after multi-agent runs complete their Critic audit stage.
                      </div>
                    )}
                  </div>
                ) : null}

                {activeTab === "messages" ? (
                  <div className="space-y-2.5 max-h-[480px] overflow-y-auto">
                    {(activeTask.messages || []).map((m: any) => (
                      <div key={m.id} className="rounded-lg border border-white/[0.07] bg-[#0c0c0f] p-3">
                        <div className="flex items-center justify-between text-[11px] mb-1.5">
                          <span className="flex items-center gap-1.5 text-zinc-200 font-medium">
                            <MessageSquare className="h-3 w-3 text-sky-400" />
                            {m.sender} <span className="text-zinc-500">→ {m.recipient}</span>
                          </span>
                          <span className="font-mono uppercase text-zinc-500">{m.message_type}</span>
                        </div>
                        <div className="text-xs text-zinc-300 whitespace-pre-wrap max-h-40 overflow-y-auto leading-relaxed">{m.content}</div>
                      </div>
                    ))}
                    {!activeTask.messages?.length ? <div className="text-xs text-zinc-500 py-6 text-center">No inter-agent messages yet.</div> : null}
                  </div>
                ) : null}

                {activeTab === "events" ? (
                  <div className="font-mono text-[11.5px] space-y-1.5 max-h-[420px] overflow-y-auto bg-[#0a0a0d] border border-white/[0.07] rounded-lg p-3">
                    {liveEvents.map((ev: any) => (
                      <div key={ev.id} className="flex items-start gap-2.5 leading-relaxed">
                        <span className={cn("shrink-0 uppercase text-[10px] mt-0.5", ev.level === "error" ? "text-rose-400" : ev.level === "warning" ? "text-amber-400" : "text-sky-400")}>
                          [{ev.event_type}]
                        </span>
                        <span className="text-zinc-300">{ev.message}</span>
                      </div>
                    ))}
                    {!liveEvents.length ? <div className="text-zinc-500">Waiting for execution telemetry...</div> : null}
                  </div>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>

        {/* Right rail: Recent runs */}
        <aside className="xl:col-span-3 space-y-3">
          <div className="surface-card rounded-xl p-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-xs font-semibold text-zinc-200 flex items-center gap-1.5">
                <Layers className="h-3.5 w-3.5 text-zinc-400" />
                Recent Tasks
              </h3>
              <Link href="/history" className="text-[11px] text-zinc-400 hover:text-zinc-200">
                All →
              </Link>
            </div>
            <div className="space-y-2">
              {recentTasks.map((t) => (
                <button
                  key={t.id}
                  onClick={() => loadTask(t.id)}
                  className={cn(
                    "w-full text-left rounded-lg border p-2.5 transition cursor-pointer",
                    activeTask?.id === t.id ? "border-sky-400/40 bg-sky-500/[0.06]" : "border-white/[0.06] bg-white/[0.015] hover:bg-white/[0.04]"
                  )}
                >
                  <div className="text-xs font-medium text-zinc-200 truncate">{t.title}</div>
                  <div className="mt-1.5 flex items-center justify-between">
                    <StatusBadge status={t.status} />
                    <span className="font-mono text-[10px] text-zinc-500">{formatCost(t.estimated_cost_usd)}</span>
                  </div>
                </button>
              ))}
              {!recentTasks.length ? <div className="text-xs text-zinc-500 py-4 text-center">No tasks submitted yet.</div> : null}
            </div>
          </div>
        </aside>
      </div>
    </AppShell>
  );
}

export default function TasksPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-[#09090b]" />}>
      <TaskCommandInner />
    </Suspense>
  );
}
