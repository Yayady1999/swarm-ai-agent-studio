"use client";

import React, { useEffect, useState } from "react";
import { Bot, Edit3, Plus, Trash2, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, EmptyState, Input, PageHeader, Select, Textarea } from "@/components/ui";
import { apiFetch } from "@/lib/api";

const EMPTY_FORM = {
  name: "",
  role: "Specialist",
  description: "",
  system_prompt: "",
  capabilities: "",
  provider_id: "auto",
  model: "auto",
  enabled_plugins: [] as string[],
  reasoning_level: "medium",
  temperature: 0.4,
  max_tokens: 2048,
  max_execution_seconds: 90,
  budget_limit_usd: 0.5,
  memory_scope: "project",
  output_format: "markdown",
};

export default function AgentsPage() {
  const [agents, setAgents] = useState<any[]>([]);
  const [providers, setProviders] = useState<any[]>([]);
  const [plugins, setPlugins] = useState<any[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<any>({ ...EMPTY_FORM });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const loadAll = async () => {
    const [a, p, pl] = await Promise.all([
      apiFetch("/api/agents").catch(() => ({ agents: [] })),
      apiFetch("/api/providers").catch(() => ({ providers: [] })),
      apiFetch("/api/plugins").catch(() => ({ plugins: [] })),
    ]);
    setAgents(a.agents || []);
    setProviders(p.providers || []);
    setPlugins(pl.plugins || []);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const openCreate = () => {
    setEditingId(null);
    setForm({ ...EMPTY_FORM });
    setError("");
    setShowModal(true);
  };

  const openEdit = (agent: any) => {
    setEditingId(agent.id);
    setForm({
      ...agent,
      capabilities: (agent.capabilities || []).join(", "),
      enabled_plugins: agent.enabled_plugins || [],
    });
    setError("");
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError("");
    const payload = {
      name: form.name,
      role: form.role,
      description: form.description,
      system_prompt: form.system_prompt,
      capabilities: String(form.capabilities || "")
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean),
      provider_id: form.provider_id,
      model: form.model || "auto",
      enabled_plugins: form.enabled_plugins,
      reasoning_level: form.reasoning_level,
      temperature: Number(form.temperature),
      max_tokens: Number(form.max_tokens),
      max_execution_seconds: Number(form.max_execution_seconds),
      budget_limit_usd: Number(form.budget_limit_usd),
      memory_scope: form.memory_scope,
      output_format: form.output_format,
    };
    try {
      if (editingId) {
        await apiFetch(`/api/agents/${editingId}`, { method: "PATCH", body: JSON.stringify(payload) });
      } else {
        await apiFetch("/api/agents", { method: "POST", body: JSON.stringify(payload) });
      }
      setShowModal(false);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this agent from your workspace?")) return;
    await apiFetch(`/api/agents/${id}`, { method: "DELETE" });
    loadAll();
  };

  const selectedProvider = providers.find((p) => p.provider_id === form.provider_id);
  const availableModels = selectedProvider?.models || selectedProvider?.catalog_models || [];

  const togglePlugin = (pid: string) => {
    setForm((prev: any) => ({
      ...prev,
      enabled_plugins: prev.enabled_plugins.includes(pid)
        ? prev.enabled_plugins.filter((x: string) => x !== pid)
        : [...prev.enabled_plugins, pid],
    }));
  };

  return (
    <AppShell>
      <PageHeader
        title="Agent Studio"
        description="Build and tune specialized AI agents with distinct models, instructions, tool permissions, memory scopes, and execution limits."
        actions={
          <Button size="sm" onClick={openCreate}>
            <Plus className="h-3.5 w-3.5" />
            Create Custom Agent
          </Button>
        }
      />

      {agents.length === 0 ? (
        <EmptyState
          icon={Bot}
          title="No agents in your roster yet"
          description="Create a custom agent here or deploy one of the 10 prebuilt specialists from Agent Marketplace."
          action={<Button onClick={openCreate}>Create First Agent</Button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {agents.map((a) => (
            <div key={a.id} className="surface-card surface-card-hover rounded-xl p-5 flex flex-col">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="h-9 w-9 rounded-lg bg-white/[0.05] border border-white/[0.08] flex items-center justify-center text-sky-400 shrink-0">
                    <Bot className="h-4 w-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-zinc-100 truncate">{a.name}</div>
                    <div className="text-[11px] text-zinc-500">{a.role}</div>
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button onClick={() => openEdit(a)} className="h-7 w-7 rounded-md hover:bg-white/[0.07] flex items-center justify-center text-zinc-400 hover:text-zinc-100">
                    <Edit3 className="h-3.5 w-3.5" />
                  </button>
                  <button onClick={() => handleDelete(a.id)} className="h-7 w-7 rounded-md hover:bg-rose-500/15 flex items-center justify-center text-zinc-400 hover:text-rose-300">
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <p className="mt-3 text-xs text-zinc-400 leading-relaxed line-clamp-2">{a.description || a.system_prompt}</p>

              <div className="mt-4 pt-3 border-t border-white/[0.06] grid grid-cols-2 gap-2 text-[11px] font-mono">
                <div>
                  <span className="text-zinc-500">Provider</span>
                  <div className="text-zinc-200 truncate">{a.provider_id === "auto" ? "Auto-Router" : a.provider_id}</div>
                </div>
                <div>
                  <span className="text-zinc-500">Model</span>
                  <div className="text-zinc-200 truncate">{a.model === "auto" ? "Optimal" : a.model}</div>
                </div>
                <div>
                  <span className="text-zinc-500">Memory / Format</span>
                  <div className="text-zinc-300">{a.memory_scope} · {a.output_format}</div>
                </div>
                <div>
                  <span className="text-zinc-500">Budget / Runs</span>
                  <div className="text-zinc-300">${Number(a.budget_limit_usd).toFixed(2)} · {a.total_runs} runs</div>
                </div>
              </div>

              {a.enabled_plugins?.length ? (
                <div className="mt-3 flex flex-wrap gap-1">
                  {a.enabled_plugins.slice(0, 4).map((pid: string) => (
                    <span key={pid} className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/[0.04] border border-white/[0.07] text-zinc-400">
                      {pid}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}

      {/* Create / Edit Modal */}
      {showModal ? (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto surface-card rounded-2xl p-6">
            <div className="flex items-center justify-between pb-4 border-b border-white/[0.08]">
              <h2 className="text-base font-semibold text-zinc-100">{editingId ? "Edit Agent" : "Create Custom Agent"}</h2>
              <button onClick={() => setShowModal(false)} className="text-zinc-400 hover:text-zinc-100">
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSave} className="mt-4 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-zinc-300 mb-1">Agent Name</label>
                  <Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Competitive Intel Analyst" />
                </div>
                <div>
                  <label className="block text-xs text-zinc-300 mb-1">Role</label>
                  <Input value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} placeholder="Researcher, Critic, Engineer..." />
                </div>
              </div>

              <div>
                <label className="block text-xs text-zinc-300 mb-1">Description</label>
                <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Concise summary of what this specialist owns" />
              </div>

              <div>
                <label className="block text-xs text-zinc-300 mb-1">System Instructions / Personality</label>
                <Textarea required rows={4} value={form.system_prompt} onChange={(e) => setForm({ ...form, system_prompt: e.target.value })} placeholder="Define expertise, rigor, decision style, and constraints..." />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-zinc-300 mb-1">AI Provider</label>
                  <Select className="w-full" value={form.provider_id} onChange={(e) => setForm({ ...form, provider_id: e.target.value, model: "auto" })}>
                    <option value="auto">Intelligent Auto-Router</option>
                    {providers.map((p) => (
                      <option key={p.provider_id} value={p.provider_id}>
                        {p.display_name} ({p.status})
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="block text-xs text-zinc-300 mb-1">Assigned Model</label>
                  <Select className="w-full" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })}>
                    <option value="auto">Optimal for task complexity</option>
                    {availableModels.map((m: any) => (
                      <option key={m.id} value={m.id}>
                        {m.name || m.id}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Reasoning Level</label>
                  <Select className="w-full text-xs" value={form.reasoning_level} onChange={(e) => setForm({ ...form, reasoning_level: e.target.value })}>
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Temperature</label>
                  <Input type="number" step="0.1" min="0" max="2" className="text-xs font-mono" value={form.temperature} onChange={(e) => setForm({ ...form, temperature: e.target.value })} />
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Max Tokens</label>
                  <Input type="number" min="128" max="16384" className="text-xs font-mono" value={form.max_tokens} onChange={(e) => setForm({ ...form, max_tokens: e.target.value })} />
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Budget Cap ($)</label>
                  <Input type="number" step="0.05" min="0.01" className="text-xs font-mono" value={form.budget_limit_usd} onChange={(e) => setForm({ ...form, budget_limit_usd: e.target.value })} />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Max Execution (s)</label>
                  <Input type="number" min="15" max="600" className="text-xs font-mono" value={form.max_execution_seconds} onChange={(e) => setForm({ ...form, max_execution_seconds: e.target.value })} />
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Memory Scope</label>
                  <Select className="w-full text-xs" value={form.memory_scope} onChange={(e) => setForm({ ...form, memory_scope: e.target.value })}>
                    <option value="project">Project Memory</option>
                    <option value="agent">Agent-Specific Memory</option>
                    <option value="task">Task Context Only</option>
                    <option value="none">Disabled</option>
                  </Select>
                </div>
                <div>
                  <label className="block text-[11px] text-zinc-400 mb-1">Output Format</label>
                  <Select className="w-full text-xs" value={form.output_format} onChange={(e) => setForm({ ...form, output_format: e.target.value })}>
                    <option value="markdown">Markdown</option>
                    <option value="structured_report">Structured Report</option>
                    <option value="json">JSON</option>
                    <option value="code">Code</option>
                  </Select>
                </div>
              </div>

              <div>
                <label className="block text-xs text-zinc-300 mb-1">Capabilities (comma-separated)</label>
                <Input value={form.capabilities} onChange={(e) => setForm({ ...form, capabilities: e.target.value })} placeholder="research, pricing, architecture, critique" />
              </div>

              <div>
                <label className="block text-xs text-zinc-300 mb-1.5">Available Plugins & Tools</label>
                <div className="flex flex-wrap gap-1.5">
                  {plugins.map((pl) => {
                    const checked = form.enabled_plugins.includes(pl.plugin_id);
                    return (
                      <button
                        key={pl.plugin_id}
                        type="button"
                        onClick={() => togglePlugin(pl.plugin_id)}
                        className={`text-[11px] px-2.5 py-1 rounded-md border cursor-pointer transition ${
                          checked ? "border-sky-400/50 bg-sky-500/15 text-sky-200" : "border-white/[0.08] bg-white/[0.02] text-zinc-400 hover:text-zinc-200"
                        }`}
                      >
                        {pl.name}
                      </button>
                    );
                  })}
                </div>
              </div>

              {error ? <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/25 rounded-lg px-3 py-2">{error}</div> : null}

              <div className="pt-3 border-t border-white/[0.08] flex justify-end gap-2">
                <Button type="button" variant="secondary" onClick={() => setShowModal(false)}>Cancel</Button>
                <Button type="submit" disabled={saving}>{saving ? "Saving..." : editingId ? "Save Changes" : "Create Agent"}</Button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </AppShell>
  );
}
