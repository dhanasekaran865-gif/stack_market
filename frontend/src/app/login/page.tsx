"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, KeyRound, Lock, Play, Shield, Users } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/components/ui/ToastProvider";

export default function LoginPage() {
  const [tab, setTab] = useState<"team" | "admin">("team");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const router = useRouter();
  const { setSession } = useAuth();
  const { pushToast } = useToast();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (tab === "team") {
        const res = await apiFetch("/api/auth/team/login", {
          method: "POST",
          body: JSON.stringify({ team_code: identifier.trim(), password }),
        });
        setSession(res.access_token, res.role, res.user);
        pushToast("Welcome to STACK MARKET", `${res.user.team_name} • ${res.user.group_name}`, "success");
        router.push("/team");
      } else {
        const res = await apiFetch("/api/auth/admin/login", {
          method: "POST",
          body: JSON.stringify({ username: identifier.trim(), password }),
        });
        setSession(res.access_token, res.role, res.user);
        pushToast("Admin Authenticated", "Master Control Dashboard unlocked.", "success");
        router.push("/admin");
      }
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Unable to connect to authentication server.";
      setError(msg);
      pushToast("Login Failed", msg, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#04070f] market-grid flex flex-col">
      <header className="max-w-6xl w-full mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
        <Link href="/" className="inline-flex items-center gap-2 text-sm text-slate-400 hover:text-white transition-colors">
          <ArrowLeft className="w-4 h-4" />
          Back to Home
        </Link>
        <BrandLogo />
      </header>

      <main className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-md panel-elevated p-7 shadow-2xl">
          <div className="text-center mb-6">
            <h1 className="text-2xl font-bold text-white tracking-tight">Exchange Portal Login</h1>
            <p className="text-sm text-slate-400 mt-1">Sign in with your assigned STACK MARKET credentials.</p>
          </div>

          {/* Role Toggle */}
          <div className="grid grid-cols-2 p-1 rounded-lg bg-slate-900/90 border border-slate-800 mb-6">
            <button
              type="button"
              onClick={() => {
                setTab("team");
                setError(null);
              }}
              className={`flex items-center justify-center gap-2 py-2 text-sm font-semibold rounded-md transition-colors ${
                tab === "team" ? "bg-blue-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Users className="w-4 h-4" />
              Team
            </button>
            <button
              type="button"
              onClick={() => {
                setTab("admin");
                setError(null);
              }}
              className={`flex items-center justify-center gap-2 py-2 text-sm font-semibold rounded-md transition-colors ${
                tab === "admin" ? "bg-violet-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              <Shield className="w-4 h-4" />
              Admin / Mod
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1.5">
                {tab === "team" ? "Team ID" : "Admin / Moderator Username"}
              </label>
              <div className="relative">
                <KeyRound className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={tab === "team" ? "e.g. SM-A01" : "e.g. admin or mod_a"}
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg bg-[#060B18] border border-slate-700 text-white text-sm placeholder:text-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg bg-[#060B18] border border-slate-700 text-white text-sm placeholder:text-slate-500 focus:outline-none focus:border-cyan-500"
                />
              </div>
            </div>

            {error && (
              <div className="p-3 rounded-lg border border-rose-500/40 bg-rose-500/10 text-rose-300 text-xs">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className={`w-full py-2.5 rounded-lg font-semibold text-sm text-white transition-colors disabled:opacity-60 ${
                tab === "team" ? "bg-blue-600 hover:bg-blue-500" : "bg-violet-600 hover:bg-violet-500"
              }`}
            >
              {submitting ? "Authenticating..." : tab === "team" ? "Enter Auction Room" : "Sign In to Control Center"}
            </button>
          </form>

          <div className="mt-6 pt-5 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
            <Link href="/display" className="hover:text-cyan-400 transition-colors">
              View Public Display
            </Link>
            <Link href="/demo" className="inline-flex items-center gap-1 text-violet-300 hover:text-violet-200 transition-colors">
              <Play className="w-3 h-3" />
              Try Demo Mode
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
