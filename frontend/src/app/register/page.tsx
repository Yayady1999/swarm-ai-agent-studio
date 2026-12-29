"use client";

import React, { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Button, Input } from "@/components/ui";

export default function RegisterPage() {
  const { register } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await register(fullName, email, password);
    } catch (err: any) {
      setError(err.message || "Could not create account.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#09090b] flex items-center justify-center p-6">
      <div className="w-full max-w-[420px] surface-card rounded-2xl p-7">
        <div className="flex items-center gap-2.5 mb-6">
          <div className="h-7 w-7 rounded-lg bg-zinc-100 text-zinc-950 flex items-center justify-center font-mono text-xs font-bold">
            SW
          </div>
          <span className="text-sm font-semibold tracking-[0.08em]">SWARM Studio</span>
        </div>

        <h1 className="text-xl font-semibold tracking-[-0.02em] text-zinc-100">Create your workspace</h1>
        <p className="mt-1 text-sm text-zinc-400">
          Your isolated workspace starts ready with 3 specialist agents, built-in research tools, and a starter DAG workflow.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">Full name</label>
            <Input
              required
              minLength={2}
              placeholder="Alex Rivera"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">Work email</label>
            <Input
              type="email"
              required
              placeholder="alex@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">Password</label>
            <Input
              type="password"
              required
              minLength={8}
              placeholder="Minimum 8 characters"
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
            {busy ? "Provisioning workspace..." : "Create workspace"}
            <ArrowRight className="h-4 w-4" />
          </Button>
        </form>

        <div className="mt-6 space-y-2 border-t border-white/[0.07] pt-4 text-[11.5px] text-zinc-400">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
            Starter trio seeded: Research Analyst, Fact Checker, Content Writer
          </div>
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
            Zero-auth research plugins enabled (PDF, CSV, Docs, Web Extract)
          </div>
        </div>

        <p className="mt-5 text-center text-xs text-zinc-400">
          Already have an account?{" "}
          <Link href="/login" className="text-sky-400 hover:text-sky-300 font-medium">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
