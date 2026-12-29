"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Lock, Sparkles } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { apiFetch } from "@/lib/api";
import { Button, Input } from "@/components/ui";

export default function LoginPage() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [oauthNote, setOauthNote] = useState("");

  useEffect(() => {
    apiFetch("/api/auth/config")
      .then((d) => {
        if (!d.google_oauth_configured) setOauthNote(d.google_oauth_note);
      })
      .catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
    } catch (err: any) {
      setError(err.message || "Unable to sign in.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#09090b] flex flex-col lg:flex-row">
      {/* Left panel — brand narrative */}
      <div className="hidden lg:flex lg:w-[52%] flex-col justify-between p-12 border-r border-white/[0.07] bg-[radial-gradient(ellipse_at_top_left,rgba(56,189,248,0.08),transparent_55%)]">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-zinc-100 text-zinc-950 flex items-center justify-center font-mono text-xs font-bold">
            SW
          </div>
          <span className="text-sm font-semibold tracking-[0.08em] text-zinc-100">SWARM</span>
        </div>

        <div className="max-w-lg">
          <h1 className="text-[38px] leading-[1.12] font-semibold tracking-[-0.035em] text-zinc-100">
            Describe what you want accomplished. Let your AI workforce handle how.
          </h1>
          <p className="mt-5 text-[15px] leading-relaxed text-zinc-400">
            Connect Gemini, OpenAI, Anthropic, OpenRouter, or local Ollama models. Deploy specialized agents, attach MCP tools, and watch multi-agent swarms collaborate, debate, fact-check, and deliver in real time.
          </p>
          <div className="mt-9 grid grid-cols-3 gap-4 border-t border-white/[0.08] pt-6 text-xs">
            <div>
              <div className="font-mono text-zinc-100 text-base">5</div>
              <div className="text-zinc-500 mt-0.5">Orchestration modes</div>
            </div>
            <div>
              <div className="font-mono text-zinc-100 text-base">18</div>
              <div className="text-zinc-500 mt-0.5">MCP-ready plugins</div>
            </div>
            <div>
              <div className="font-mono text-zinc-100 text-base">10</div>
              <div className="text-zinc-500 mt-0.5">Specialist templates</div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-zinc-500">
          <Lock className="h-3.5 w-3.5 text-emerald-400" />
          API keys encrypted at rest with Fernet · Never exposed to browser code
        </div>
      </div>

      {/* Right panel — auth form */}
      <div className="flex-1 flex items-center justify-center p-6 lg:p-12">
        <div className="w-full max-w-[380px]">
          <div className="lg:hidden flex items-center gap-2 mb-8">
            <div className="h-7 w-7 rounded-lg bg-zinc-100 text-zinc-950 flex items-center justify-center font-mono text-xs font-bold">
              SW
            </div>
            <span className="text-sm font-semibold tracking-[0.08em]">SWARM</span>
          </div>

          <h2 className="text-xl font-semibold tracking-[-0.02em] text-zinc-100">Sign in to SWARM</h2>
          <p className="mt-1 text-sm text-zinc-400">Access your agents, encrypted provider vault, and execution history.</p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="block text-xs font-medium text-zinc-300 mb-1.5">Email</label>
              <Input
                type="email"
                required
                placeholder="you@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-zinc-300 mb-1.5">Password</label>
              <Input
                type="password"
                required
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {error ? (
              <div className="rounded-lg border border-rose-500/25 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </div>
            ) : null}

            <Button type="submit" disabled={busy} className="w-full h-10">
              {busy ? "Signing in..." : "Sign in"}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>

          {oauthNote ? (
            <div className="mt-5 rounded-lg border border-white/[0.08] bg-white/[0.02] px-3 py-2.5 text-[11.5px] text-zinc-400 flex items-start gap-2">
              <Sparkles className="h-3.5 w-3.5 text-zinc-500 shrink-0 mt-0.5" />
              <span>{oauthNote}</span>
            </div>
          ) : null}

          <p className="mt-6 text-center text-xs text-zinc-400">
            New to SWARM?{" "}
            <Link href="/register" className="text-sky-400 hover:text-sky-300 font-medium">
              Create your workspace
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
