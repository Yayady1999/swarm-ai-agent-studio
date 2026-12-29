"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  addEdge,
  useEdgesState,
  useNodesState,
  type Connection,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Bot, GitBranch, Play, Plus, Save, ShieldAlert, ArrowRightCircle, CheckCircle2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Button, Input, PageHeader, Select, StatusBadge } from "@/components/ui";
import { apiFetch, formatCost, formatTokens } from "@/lib/api";

function SwarmNode({ data }: { data: any }) {
  const typeMeta: Record<string, { border: string; badge: string; icon: any }> = {
    input: { border: "border-zinc-500/40", badge: "INPUT", icon: ArrowRightCircle },
    agent: { border: "border-sky-400/45", badge: "AGENT", icon: Bot },
    condition: { border: "border-amber-400/45", badge: "CONDITION", icon: GitBranch },
    approval: { border: "border-rose-400/45", badge: "APPROVAL GATE", icon: ShieldAlert },
    output: { border: "border-emerald-400/45", badge: "OUTPUT", icon: CheckCircle2 },
  };
  const m = typeMeta[data.nodeType] || typeMeta.agent;
  const Icon = m.icon;
  return (
    <div className={`min-w-[190px] rounded-xl border ${m.border} bg-[#121216] px-3.5 py-2.5 shadow-lg`}>
      <Handle type="target" position={Position.Left} className="!bg-zinc-400 !w-2.5 !h-2.5 !border-[#121216]" />
      <div className="flex items-center gap-1.5 text-[9.5px] font-mono tracking-wider text-zinc-400">
        <Icon className="h-3 w-3 text-zinc-300" />
        {m.badge}
      </div>
      <div className="text-[13px] font-medium text-zinc-100 mt-1">{data.label}</div>
      {data.instructions ? <div className="text-[10.5px] text-zinc-500 mt-0.5 line-clamp-1">{data.instructions}</div> : null}
      <Handle type="source" position={Position.Right} className="!bg-sky-400 !w-2.5 !h-2.5 !border-[#121216]" />
    </div>
  );
}

const nodeTypes = { custom: SwarmNode };

export default function WorkflowsPage() {
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [agents, setAgents] = useState<any[]>([]);
  const [activeWfId, setActiveWfId] = useState<string>("");
  const [wfName, setWfName] = useState("");
  const [runInput, setRunInput] = useState("Evaluate the top three vector databases for a 10M-document production SaaS.");
  const [runResult, setRunResult] = useState<any | null>(null);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");

  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);

  const loadWorkflows = async () => {
    const [w, a] = await Promise.all([apiFetch("/api/workflows"), apiFetch("/api/agents")]);
    setWorkflows(w.workflows || []);
    setAgents(a.agents || []);
    if (w.workflows?.length && !activeWfId) {
      const first = w.workflows[0];
      setActiveWfId(first.id);
      setWfName(first.name);
      setNodes(first.nodes || []);
      setEdges(first.edges || []);
    }
  };

  useEffect(() => {
    loadWorkflows();
  }, []);

  const selectWorkflow = (id: string) => {
    const wf = workflows.find((x) => x.id === id);
    if (!wf) return;
    setActiveWfId(wf.id);
    setWfName(wf.name);
    setNodes(wf.nodes || []);
    setEdges(wf.edges || []);
    setRunResult(null);
    setMsg("");
  };

  const onConnect = useCallback((params: Connection) => setEdges((eds) => addEdge({ ...params, animated: true }, eds)), [setEdges]);

  const addNode = (nodeType: "agent" | "condition" | "approval" | "output") => {
    const id = `n-${Date.now().toString(36)}`;
    const defaultAgent = agents[0];
    const labelMap = {
      agent: defaultAgent ? defaultAgent.name : "Specialist Agent",
      condition: "Check Condition",
      approval: "Human Approval Gate",
      output: "Final Deliverable",
    };
    setNodes((nds) => [
      ...nds,
      {
        id,
        type: "custom",
        position: { x: 180 + nds.length * 80, y: 120 + (nds.length % 3) * 70 },
        data: {
          label: labelMap[nodeType],
          nodeType,
          agentId: nodeType === "agent" ? defaultAgent?.id : undefined,
          instructions: nodeType === "agent" ? "Analyze upstream findings and contribute specialized output." : "",
        },
      },
    ]);
  };

  const saveWorkflow = async () => {
    setSaving(true);
    setMsg("");
    try {
      if (activeWfId) {
        await apiFetch(`/api/workflows/${activeWfId}`, {
          method: "PUT",
          body: JSON.stringify({ name: wfName, nodes, edges }),
        });
        setMsg("Workflow saved.");
      } else {
        const created = await apiFetch("/api/workflows", {
          method: "POST",
          body: JSON.stringify({ name: wfName || "Untitled Workflow", nodes, edges }),
        });
        setActiveWfId(created.id);
        setMsg("Workflow created.");
      }
      await loadWorkflows();
    } finally {
      setSaving(false);
    }
  };

  const executeWf = async () => {
    if (!activeWfId) {
      await saveWorkflow();
      return;
    }
    setRunning(true);
    setMsg("");
    try {
      const res = await apiFetch(`/api/workflows/${activeWfId}/run`, {
        method: "POST",
        body: JSON.stringify({ input_prompt: runInput }),
      });
      setRunResult(res);
    } catch (err: any) {
      setMsg(err.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <AppShell>
      <PageHeader
        title="Workflow Builder"
        description="Compose reusable multi-agent DAG pipelines visually. Connect agents, conditional branches, and human approval gates — then save and run live."
        actions={
          <>
            <Select className="h-8 text-xs" value={activeWfId} onChange={(e) => selectWorkflow(e.target.value)}>
              {workflows.map((w) => (
                <option key={w.id} value={w.id}>{w.name}</option>
              ))}
            </Select>
            <Button size="sm" variant="secondary" onClick={saveWorkflow} disabled={saving}>
              <Save className="h-3.5 w-3.5" />
              {saving ? "Saving..." : "Save"}
            </Button>
          </>
        }
      />

      {/* Node toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <Input className="h-8 w-56 text-xs" value={wfName} onChange={(e) => setWfName(e.target.value)} placeholder="Workflow name" />
          <Button size="sm" variant="secondary" onClick={() => addNode("agent")}><Plus className="h-3 w-3" /> Agent</Button>
          <Button size="sm" variant="secondary" onClick={() => addNode("condition")}><Plus className="h-3 w-3" /> Condition</Button>
          <Button size="sm" variant="secondary" onClick={() => addNode("approval")}><Plus className="h-3 w-3" /> Approval Gate</Button>
          <Button size="sm" variant="secondary" onClick={() => addNode("output")}><Plus className="h-3 w-3" /> Output</Button>
        </div>
        {msg ? <span className="text-xs text-emerald-300">{msg}</span> : null}
      </div>

      {/* Interactive React Flow Canvas */}
      <div className="surface-card rounded-2xl overflow-hidden h-[460px]">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          nodeTypes={nodeTypes}
          fitView
        >
          <Background color="rgba(255,255,255,0.06)" gap={20} size={1} />
          <Controls />
          <MiniMap nodeColor="#38bdf8" maskColor="rgba(9,9,11,0.7)" />
        </ReactFlow>
      </div>

      {/* Execute Panel */}
      <div className="mt-4 surface-card rounded-xl p-4 space-y-3">
        <div className="flex flex-col sm:flex-row gap-2.5">
          <Input className="flex-1" value={runInput} onChange={(e) => setRunInput(e.target.value)} placeholder="Input task prompt passed to the workflow's Input node..." />
          <Button onClick={executeWf} disabled={running}>
            <Play className="h-3.5 w-3.5" />
            {running ? "Executing DAG..." : "Execute Workflow"}
          </Button>
        </div>

        {runResult ? (
          <div className="pt-3 border-t border-white/[0.07] space-y-3">
            <div className="flex items-center gap-3 text-xs font-mono">
              <StatusBadge status={runResult.status} />
              <span className="text-zinc-400">{formatTokens(runResult.total_tokens)} tokens</span>
              <span className="text-zinc-400">{formatCost(runResult.estimated_cost_usd)}</span>
            </div>
            {runResult.error_message ? <div className="text-xs text-rose-300">{runResult.error_message}</div> : null}
            {runResult.status === "awaiting_approval" ? (
              <div className="text-xs text-amber-200 bg-amber-500/10 border border-amber-500/25 rounded-lg p-3">
                Workflow paused at a Human Approval Gate. Open <strong>Execution History → Approvals</strong> to approve or reject continuation.
              </div>
            ) : null}
            {runResult.final_output ? (
              <div className="swarm-prose max-h-72 overflow-y-auto bg-[#0c0c0f] rounded-lg border border-white/[0.07] p-4">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{runResult.final_output}</ReactMarkdown>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </AppShell>
  );
}
