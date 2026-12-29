"use client";

import React, { useEffect, useState } from "react";
import { Play, Plug, Plus, Settings2, Shield, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, Input, PageHeader, Select, StatusBadge, Textarea, cn } from "@/components/ui";
import { apiFetch } from "@/lib/api";

const CATEGORIES = ["All", "Research", "Data & Analytics", "Development", "Productivity", "Communication"];

export default function PluginsPage() {
  const [plugins, setPlugins] = useState<any[]>([]);
  const [category, setCategory] = useState("All");
  const [configPlugin, setConfigPlugin] = useState<any | null>(null);
  const [configValues, setConfigValues] = useState<Record<string, string>>({});
  const [mcpEndpoint, setMcpEndpoint] = useState("");
  const [testTool, setTestTool] = useState<string>("");
  const [testArgs, setTestArgs] = useState<string>("{}");
  const [testResult, setTestResult] = useState<string>("");
  const [saving, setSaving] = useState(false);

  const [showCustomMCP, setShowCustomMCP] = useState(false);
  const [customMCP, setCustomMCP] = useState({ plugin_id: "", name: "", category: "Development", description: "", mcp_endpoint: "", bearer_token: "" });
  const [mcpError, setMcpError] = useState("");

  const loadPlugins = async () => {
    const data = await apiFetch("/api/plugins");
    setPlugins(data.plugins || []);
  };

  useEffect(() => {
    loadPlugins();
  }, []);

  const toggleEnable = async (pl: any) => {
    await apiFetch(`/api/plugins/${pl.plugin_id}`, {
      method: "PUT",
      body: JSON.stringify({ is_enabled: !pl.is_enabled }),
    });
    loadPlugins();
  };

  const openConfig = (pl: any) => {
    setConfigPlugin(pl);
    setConfigValues({});
    setMcpEndpoint(pl.mcp_endpoint || "");
    setTestTool(pl.tools?.[0]?.name || "");
    setTestArgs(JSON.stringify(pl.plugin_id === "website_extract" ? { url: "https://example.com" } : {}, null, 2));
    setTestResult("");
  };

  const saveConfig = async () => {
    if (!configPlugin) return;
    setSaving(true);
    try {
      await apiFetch(`/api/plugins/${configPlugin.plugin_id}`, {
        method: "PUT",
        body: JSON.stringify({ config: configValues, mcp_endpoint: mcpEndpoint || undefined, is_enabled: true }),
      });
      await loadPlugins();
      setConfigPlugin(null);
    } finally {
      setSaving(false);
    }
  };

  const runToolTest = async () => {
    if (!configPlugin || !testTool) return;
    setTestResult("Executing tool...");
    try {
      const parsed = JSON.parse(testArgs || "{}");
      const res = await apiFetch(`/api/plugins/${configPlugin.plugin_id}/execute`, {
        method: "POST",
        body: JSON.stringify({ tool_name: testTool, arguments: parsed }),
      });
      setTestResult(JSON.stringify(res, null, 2));
    } catch (err: any) {
      setTestResult(`Error: ${err.message}`);
    }
  };

  const handleAddCustomMCP = async (e: React.FormEvent) => {
    e.preventDefault();
    setMcpError("");
    try {
      await apiFetch("/api/plugins/custom-mcp", { method: "POST", body: JSON.stringify(customMCP) });
      setShowCustomMCP(false);
      setCustomMCP({ plugin_id: "", name: "", category: "Development", description: "", mcp_endpoint: "", bearer_token: "" });
      loadPlugins();
    } catch (err: any) {
      setMcpError(err.message);
    }
  };

  const filtered = category === "All" ? plugins : plugins.filter((p) => p.category === category);

  return (
    <AppShell>
      <PageHeader
        title="Plugins & Integrations"
        description="MCP-standard tool marketplace. Built-in Research & CSV tools work immediately; external SaaS integrations explicitly show their credential or OAuth dependencies."
        actions={
          <Button size="sm" onClick={() => setShowCustomMCP(true)}>
            <Plus className="h-3.5 w-3.5" />
            Register Custom MCP Server
          </Button>
        }
      />

      {/* Category tabs */}
      <div className="flex flex-wrap gap-1.5 mb-5">
        {CATEGORIES.map((cat) => (
          <button
            key={cat}
            onClick={() => setCategory(cat)}
            className={cn(
              "px-3 py-1.5 rounded-lg text-xs border transition cursor-pointer",
              category === cat ? "border-white/[0.2] bg-white/[0.08] text-zinc-100 font-medium" : "border-white/[0.07] text-zinc-400 hover:text-zinc-200"
            )}
          >
            {cat}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filtered.map((pl) => (
          <div key={pl.plugin_id} className="surface-card surface-card-hover rounded-xl p-5 flex flex-col">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="h-9 w-9 rounded-lg bg-white/[0.04] border border-white/[0.08] flex items-center justify-center text-zinc-200 shrink-0">
                  <Plug className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <div className="text-sm font-semibold text-zinc-100 truncate">{pl.name}</div>
                  <div className="text-[11px] text-zinc-500">{pl.category}</div>
                </div>
              </div>
              <button
                onClick={() => toggleEnable(pl)}
                className={cn(
                  "h-5 w-9 rounded-full border transition p-0.5 cursor-pointer shrink-0",
                  pl.is_enabled ? "bg-emerald-500/25 border-emerald-500/40" : "bg-zinc-800 border-white/10"
                )}
                title={pl.is_enabled ? "Disable plugin" : "Enable plugin"}
              >
                <div className={cn("h-3.5 w-3.5 rounded-full transition-transform", pl.is_enabled ? "translate-x-4 bg-emerald-400" : "translate-x-0 bg-zinc-500")} />
              </button>
            </div>

            <p className="mt-3 text-xs text-zinc-400 leading-relaxed flex-1">{pl.description}</p>

            <div className="mt-3 flex flex-wrap items-center gap-1.5">
              <StatusBadge status={pl.status === "not_configured" ? pl.implementation_status : pl.status} />
              <span className="text-[10.5px] font-mono text-zinc-500">{pl.tools?.length || 0} tools</span>
            </div>

            <div className="mt-3 flex flex-wrap gap-1">
              {(pl.permissions || []).slice(0, 2).map((perm: string) => (
                <span key={perm} className="inline-flex items-center gap-1 text-[10px] font-mono text-zinc-500 bg-white/[0.025] border border-white/[0.06] rounded px-1.5 py-0.5">
                  <Shield className="h-2.5 w-2.5" /> {perm}
                </span>
              ))}
            </div>

            <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-between">
              <span className="text-[10.5px] text-zinc-500 truncate max-w-[170px]">{pl.is_enabled ? "Enabled for agents" : "Disabled"}</span>
              <Button size="sm" variant="secondary" onClick={() => openConfig(pl)}>
                <Settings2 className="h-3.5 w-3.5" />
                Configure & Test
              </Button>
            </div>
          </div>
        ))}
      </div>

      {/* Configure & Test Drawer Modal */}
      {configPlugin ? (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-xl max-h-[90vh] overflow-y-auto surface-card rounded-2xl p-6 space-y-4">
            <div className="flex items-start justify-between border-b border-white/[0.08] pb-3">
              <div>
                <h2 className="text-base font-semibold text-zinc-100">{configPlugin.name}</h2>
                <p className="text-xs text-zinc-400 mt-0.5">{configPlugin.docs_note}</p>
              </div>
              <button onClick={() => setConfigPlugin(null)} className="text-zinc-400 hover:text-zinc-100">
                <X className="h-4 w-4" />
              </button>
            </div>

            {(configPlugin.required_config_fields || []).map((f: any) => (
              <div key={f.key}>
                <label className="block text-xs text-zinc-300 mb-1">
                  {f.label}
                  {configPlugin.config_keys_set?.includes(f.key) ? <span className="ml-2 text-emerald-400 text-[10.5px]">Saved</span> : null}
                </label>
                <Input
                  type={f.type === "secret" ? "password" : "text"}
                  placeholder={f.type === "secret" ? "Encrypted at rest — leave blank to keep existing" : "Enter value"}
                  value={configValues[f.key] || ""}
                  onChange={(e) => setConfigValues({ ...configValues, [f.key]: e.target.value })}
                />
              </div>
            ))}

            <div>
              <label className="block text-xs text-zinc-300 mb-1">MCP HTTP Server Endpoint (optional)</label>
              <Input placeholder="https://mcp.example.com/rpc" value={mcpEndpoint} onChange={(e) => setMcpEndpoint(e.target.value)} />
            </div>

            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setConfigPlugin(null)}>Close</Button>
              <Button size="sm" disabled={saving} onClick={saveConfig}>{saving ? "Saving..." : "Save Configuration"}</Button>
            </div>

            {/* Interactive Tool Runner */}
            {configPlugin.tools?.length ? (
              <div className="pt-4 border-t border-white/[0.08] space-y-2.5">
                <div className="text-xs font-semibold text-zinc-200">Test Tool Execution (Write actions require HITL approval)</div>
                <div className="flex gap-2">
                  <Select className="flex-1 text-xs" value={testTool} onChange={(e) => setTestTool(e.target.value)}>
                    {configPlugin.tools.map((t: any) => (
                      <option key={t.name} value={t.name}>{t.name}{t.is_write_action ? " (approval gated)" : ""}</option>
                    ))}
                  </Select>
                  <Button size="sm" variant="secondary" onClick={runToolTest}>
                    <Play className="h-3 w-3" /> Run
                  </Button>
                </div>
                <Textarea rows={3} className="font-mono text-xs" value={testArgs} onChange={(e) => setTestArgs(e.target.value)} />
                {testResult ? (
                  <pre className="rounded-lg bg-[#0a0a0d] border border-white/[0.08] p-3 text-[11px] font-mono text-zinc-300 max-h-48 overflow-auto">
                    {testResult}
                  </pre>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Custom MCP Server Modal */}
      {showCustomMCP ? (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
          <form onSubmit={handleAddCustomMCP} className="w-full max-w-lg surface-card rounded-2xl p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-white/[0.08] pb-3">
              <h2 className="text-base font-semibold text-zinc-100">Register Custom MCP Server</h2>
              <button type="button" onClick={() => setShowCustomMCP(false)} className="text-zinc-400 hover:text-zinc-100"><X className="h-4 w-4" /></button>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-zinc-300 mb-1">Plugin ID (slug)</label>
                <Input required pattern="[a-z0-9_-]+" placeholder="acme-crm" value={customMCP.plugin_id} onChange={(e) => setCustomMCP({ ...customMCP, plugin_id: e.target.value })} />
              </div>
              <div>
                <label className="block text-xs text-zinc-300 mb-1">Display Name</label>
                <Input required placeholder="Acme CRM MCP" value={customMCP.name} onChange={(e) => setCustomMCP({ ...customMCP, name: e.target.value })} />
              </div>
            </div>
            <div>
              <label className="block text-xs text-zinc-300 mb-1">MCP JSON-RPC Endpoint URL (https://)</label>
              <Input required placeholder="https://mcp.acme.com/v1" value={customMCP.mcp_endpoint} onChange={(e) => setCustomMCP({ ...customMCP, mcp_endpoint: e.target.value })} />
            </div>
            <div>
              <label className="block text-xs text-zinc-300 mb-1">Bearer Token (optional, encrypted at rest)</label>
              <Input type="password" value={customMCP.bearer_token} onChange={(e) => setCustomMCP({ ...customMCP, bearer_token: e.target.value })} />
            </div>
            {mcpError ? <div className="text-xs text-rose-300">{mcpError}</div> : null}
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="secondary" onClick={() => setShowCustomMCP(false)}>Cancel</Button>
              <Button type="submit">Connect & Discover Tools</Button>
            </div>
          </form>
        </div>
      ) : null}
    </AppShell>
  );
}
