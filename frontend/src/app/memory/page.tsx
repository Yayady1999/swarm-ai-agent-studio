"use client";

import React, { useEffect, useState } from "react";
import { Brain, Plus, Search, Trash2, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, EmptyState, Input, PageHeader, Select, Textarea } from "@/components/ui";
import { apiFetch, timeAgo } from "@/lib/api";

export default function MemoryPage() {
  const [memories, setMemories] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [scopeFilter, setScopeFilter] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ title: "", content: "", scope: "project", tags: "" });

  const loadMemories = async (q = query, scope = scopeFilter) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (scope) params.set("scope", scope);
    const data = await apiFetch(`/api/memory?${params.toString()}`);
    setMemories(data.memories || []);
  };

  useEffect(() => {
    loadMemories("", "");
  }, []);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/api/memory", {
      method: "POST",
      body: JSON.stringify({
        title: form.title,
        content: form.content,
        scope: form.scope,
        tags: form.tags.split(",").map((x) => x.trim()).filter(Boolean),
      }),
    });
    setForm({ title: "", content: "", scope: "project", tags: "" });
    setShowAdd(false);
    loadMemories();
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`/api/memory/${id}`, { method: "DELETE" });
    loadMemories();
  };

  return (
    <AppShell>
      <PageHeader
        title="Memory Bank"
        description="Persistent, scoped memory shared with your agents subject to user and project boundaries. Automatically populated by completed deliverables and semantic search."
        actions={
          <Button size="sm" onClick={() => setShowAdd(true)}>
            <Plus className="h-3.5 w-3.5" /> Add Memory
          </Button>
        }
      />

      <div className="flex flex-wrap gap-2.5 mb-5">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="h-3.5 w-3.5 text-zinc-500 absolute left-3 top-2.5" />
          <Input
            className="pl-8"
            placeholder="Semantic search memories..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadMemories()}
          />
        </div>
        <Select value={scopeFilter} onChange={(e) => { setScopeFilter(e.target.value); loadMemories(query, e.target.value); }}>
          <option value="">All Scopes</option>
          <option value="project">Project Memory</option>
          <option value="agent">Agent Memory</option>
          <option value="task">Task Context</option>
        </Select>
        <Button variant="secondary" onClick={() => loadMemories()}>Search</Button>
      </div>

      {memories.length === 0 ? (
        <EmptyState
          icon={Brain}
          title="No memories stored yet"
          description="Completed swarm tasks save deliverables here automatically, or add durable facts, style guides, and architecture decisions manually."
          action={<Button onClick={() => setShowAdd(true)}>Add First Memory</Button>}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {memories.map((m) => (
            <div key={m.id} className="surface-card rounded-xl p-5 flex flex-col">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded bg-sky-500/10 text-sky-300 border border-sky-500/20">
                      {m.scope}
                    </span>
                    {m.similarity != null ? (
                      <span className="font-mono text-[10px] text-emerald-300">match {(m.similarity * 100).toFixed(0)}%</span>
                    ) : null}
                    <span className="text-[10.5px] text-zinc-500">{m.source}</span>
                  </div>
                  <h3 className="text-sm font-medium text-zinc-100 mt-1.5">{m.title}</h3>
                </div>
                <button onClick={() => handleDelete(m.id)} className="text-zinc-500 hover:text-rose-300">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <p className="mt-2 text-xs text-zinc-400 leading-relaxed whitespace-pre-wrap line-clamp-5 flex-1">{m.content}</p>
              <div className="mt-3 pt-2.5 border-t border-white/[0.06] flex items-center justify-between text-[11px] text-zinc-500 font-mono">
                <span>{(m.tags || []).slice(0, 3).map((t: string) => `#${t}`).join(" ")}</span>
                <span>{m.access_count} reads · {timeAgo(m.updated_at)}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {showAdd ? (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
          <form onSubmit={handleAdd} className="w-full max-w-lg surface-card rounded-2xl p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <h2 className="text-base font-semibold text-zinc-100">Add Persistent Memory</h2>
              <button type="button" onClick={() => setShowAdd(false)} className="text-zinc-400 hover:text-zinc-100"><X className="h-4 w-4" /></button>
            </div>
            <div>
              <label className="block text-xs text-zinc-300 mb-1">Title</label>
              <Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Product Pricing Principles" />
            </div>
            <div>
              <label className="block text-xs text-zinc-300 mb-1">Scope</label>
              <Select className="w-full" value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })}>
                <option value="project">Project-level (shared across workspace)</option>
                <option value="agent">Agent-specific</option>
                <option value="task">Task context</option>
              </Select>
            </div>
            <div>
              <label className="block text-xs text-zinc-300 mb-1">Content</label>
              <Textarea required rows={4} value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
            </div>
            <div>
              <label className="block text-xs text-zinc-300 mb-1">Tags (comma-separated)</label>
              <Input value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} placeholder="strategy, pricing, security" />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setShowAdd(false)}>Cancel</Button>
              <Button type="submit">Save Memory</Button>
            </div>
          </form>
        </div>
      ) : null}
    </AppShell>
  );
}
