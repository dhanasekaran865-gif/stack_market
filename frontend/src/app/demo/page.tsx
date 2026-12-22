"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, FlaskConical, Play, RotateCcw, Square, Radio } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { LiveTimer } from "@/components/LiveTimer";
import { StatusBadge } from "@/components/StatusBadge";
import { API_URL } from "@/lib/api";
import { useMarketWebSocket } from "@/lib/ws";
import { useToast } from "@/components/ui/ToastProvider";
import type { GroupSnapshot } from "@/lib/types";

interface DemoState {
  mode: string;
  warning: string;
  simulation_running: boolean;
  groups: GroupSnapshot[];
}

export default function DemoSandboxPage() {
  const [state, setState] = useState<DemoState | null>(null);
  const [busy, setBusy] = useState(false);
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/demo/state`, { cache: "no-store" });
      if (res.ok) setState(await res.json());
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, [load]);

  const wsConnected = useMarketWebSocket("demo", () => load(), load);

  const action = async (endpoint: string, label: string) => {
    setBusy(true);
    try {
      const res = await fetch(`${API_URL}/api/demo/${endpoint}`, { method: "POST" });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || `Request failed (${res.status})`);
      }
      const json = await res.json();
      if (json.snapshot) setState(json.snapshot);
      pushToast("Demo Sandbox", label, "info");
    } catch (err) {
      pushToast("Demo Error", err instanceof Error ? err.message : "Could not communicate with demo engine.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#04070f] market-grid text-slate-100">
      <header className="border-b border-violet-500/30 bg-[#08091a]/90 px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <Link href="/" className="text-slate-400 hover:text-white inline-flex items-center gap-1.5 text-sm">
            <ArrowLeft className="w-4 h-4" /> Home
          </Link>
          <BrandLogo compact />
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-violet-500/15 border border-violet-500/40 text-violet-300 text-xs font-semibold">
            <FlaskConical className="w-3.5 h-3.5" />
            ISOLATED DEMO SANDBOX
          </div>
        </div>
        <div className="flex items-center gap-2.5">
          <span className={`inline-flex items-center gap-1 text-xs font-mono ${wsConnected ? "text-emerald-400" : "text-amber-400"}`}>
            <Radio className="w-3.5 h-3.5" /> {wsConnected ? "WS LIVE" : "CONNECTING"}
          </span>
          {!state?.simulation_running ? (
            <button
              onClick={() => action("start", "Simulated bot bidding started across all 4 groups.")}
              disabled={busy}
              className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" /> Start Simulation
            </button>
          ) : (
            <button
              onClick={() => action("stop", "Demo simulation paused.")}
              disabled={busy}
              className="px-3.5 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
            >
              <Square className="w-3.5 h-3.5" /> Stop Simulation
            </button>
          )}
          <button
            onClick={() => action("reset", "Demo database reset with 40 fresh sample teams.")}
            disabled={busy}
            className="px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset Demo
          </button>
        </div>
      </header>

      <main className="max-w-7xl mx-auto p-6">
        <div className="mb-6 p-4 rounded-xl border border-violet-500/30 bg-violet-500/10 text-violet-200 text-sm">
          <strong>Strict Isolation Guarantee:</strong> Demo Mode runs on a completely separate database (<code className="font-mono text-xs">stack_market_demo.db</code>) with 40 simulated bot teams. Real event data, balances, and audit logs are never touched.
        </div>

        <div className="grid md:grid-cols-2 gap-5">
          {(state?.groups || []).map((g) => {
            const auc = g.active_auction;
            return (
              <div key={g.id} className="panel p-5">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-lg font-bold text-white">{g.group_name} (Demo)</h2>
                    <p className="text-xs font-mono text-slate-400">
                      {g.current_category?.code}: {g.current_category?.name}
                    </p>
                  </div>
                  <StatusBadge status={g.status} />
                </div>

                {auc ? (
                  <div className="mt-4 p-4 rounded-lg bg-[#060B18] border border-slate-800">
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <div className="text-[11px] font-mono text-cyan-400">
                          Lot #{auc.slot_number} • {auc.slots_remaining} slot(s) left
                        </div>
                        <div className="text-xl font-bold text-white mt-0.5">{auc.product_name}</div>
                      </div>
                      <LiveTimer
                        endsAt={auc.ends_at}
                        serverNow={auc.server_now}
                        status={auc.status}
                        secondsRemainingFallback={auc.seconds_remaining}
                        size="md"
                      />
                    </div>
                    <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
                      <div>
                        <div className="text-xs text-slate-500">Highest Bid</div>
                        <div className="font-mono text-xl font-bold text-cyan-300">
                          {auc.current_highest_bid !== null ? `${auc.current_highest_bid} SC` : `${auc.base_price} SC`}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-slate-500">Leading Bot</div>
                        <div className="font-semibold text-white truncate">
                          {auc.highest_bidder_team_name || "Awaiting Bids"}
                        </div>
                      </div>
                    </div>
                    {auc.recent_bids.length > 0 && (
                      <div className="mt-3 pt-3 border-t border-slate-800/80 space-y-1 max-h-24 overflow-y-auto">
                        {auc.recent_bids.slice(0, 4).map((b) => (
                          <div key={b.id} className="flex items-center justify-between text-xs font-mono">
                            <span className="text-slate-400">{b.team_name}</span>
                            <span className="text-emerald-400">{b.bid_amount} SC</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="mt-4 p-6 rounded-lg border border-dashed border-slate-800 text-center text-sm text-slate-400">
                    Click <strong>Start Simulation</strong> above to launch automated live bidding.
                  </div>
                )}

                <div className="mt-4 flex items-center justify-between text-xs font-mono text-slate-400">
                  <span>Spent: {g.total_spent} SC</span>
                  <span>Unpurchased: {g.teams_yet_to_purchase}/{g.total_teams}</span>
                </div>
              </div>
            );
          })}
        </div>
      </main>
    </div>
  );
}
