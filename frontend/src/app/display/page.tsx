"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Radio, Trophy, ArrowLeft } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { LiveTimer } from "@/components/LiveTimer";
import { StatusBadge } from "@/components/StatusBadge";
import { API_URL } from "@/lib/api";
import { useMarketWebSocket } from "@/lib/ws";

interface PublicDisplayPayload {
  event_name: string;
  tagline: string;
  server_now: string;
  stats: {
    total_teams: number;
    total_groups: number;
    total_categories: number;
    total_purchases: number;
    expected_purchases: number;
    total_spent: number;
  };
  groups: {
    id: number;
    group_code: string;
    group_name: string;
    status: string;
    total_teams: number;
    completed_categories_count: number;
    total_categories: number;
    current_category: { code: string; name: string; sequence_number: number } | null;
    teams_yet_to_purchase: number;
    total_spent: number;
    active_auction: {
      id: number;
      product_name: string;
      category_name: string;
      category_code: string;
      slot_number: number;
      total_slots: number;
      slots_remaining: number;
      status: string;
      base_price: number;
      current_highest_bid: number | null;
      highest_bidder_team_name: string | null;
      extension_count: number;
      ends_at: string | null;
      seconds_remaining: number;
      server_now: string;
    } | null;
  }[];
  recent_winners: {
    id: number;
    group_code: string;
    team_name: string;
    category_code: string;
    product_name: string;
    winning_amount: number;
    created_at: string;
  }[];
}

export default function PublicDisplayPage() {
  const [data, setData] = useState<PublicDisplayPayload | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/public/display`, { cache: "no-store" });
      if (res.ok) setData(await res.json());
    } catch {
      // ignore transient
    }
  }, []);

  useEffect(() => {
    load();
    const poll = setInterval(load, 10000);
    return () => clearInterval(poll);
  }, [load]);

  const wsConnected = useMarketWebSocket(
    "public",
    () => {
      load();
    },
    load
  );

  const pct =
    data && data.stats.expected_purchases > 0
      ? Math.round((data.stats.total_purchases / data.stats.expected_purchases) * 100)
      : 0;

  return (
    <div className="min-h-screen bg-[#03060c] market-grid text-slate-100 flex flex-col">
      {/* Header suitable for LED wall */}
      <header className="border-b border-slate-800/80 bg-[#04070f]/95 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-5">
          <Link href="/" className="text-slate-500 hover:text-slate-300 transition-colors" title="Back to Landing">
            <ArrowLeft className="w-5 h-5" />
          </Link>
          <BrandLogo />
          <span className="hidden md:inline-block text-sm text-slate-400 border-l border-slate-800 pl-4">
            {data?.tagline || "Bid Smart. Build Better. Think Beyond."}
          </span>
        </div>
        <div className="flex items-center gap-6">
          <div className="hidden sm:flex items-center gap-5 font-mono text-xs tabular-nums">
            <div>
              <span className="text-slate-500 mr-1.5">PROGRESS</span>
              <span className="text-cyan-400 font-bold">{pct}%</span>
            </div>
            <div>
              <span className="text-slate-500 mr-1.5">TOTAL SPENT</span>
              <span className="text-white font-bold">{data?.stats.total_spent ?? 0} SC</span>
            </div>
            <div>
              <span className="text-slate-500 mr-1.5">AWARDS</span>
              <span className="text-white font-bold">
                {data?.stats.total_purchases ?? 0}/{data?.stats.expected_purchases ?? 0}
              </span>
            </div>
          </div>
          <div className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full border ${
            wsConnected
              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
              : "border-amber-500/40 bg-amber-500/10 text-amber-300"
          }`}>
            <Radio className="w-3.5 h-3.5" />
            {wsConnected ? "LIVE FEED" : "SYNCING"}
          </div>
        </div>
      </header>

      {/* Progress bar */}
      <div className="h-1 bg-slate-900 w-full">
        <div className="h-full bg-gradient-to-r from-blue-500 via-cyan-400 to-violet-500 transition-all duration-500" style={{ width: `${pct}%` }} />
      </div>

      {/* 4 Simultaneous Group Rooms */}
      <main className="flex-1 p-6 grid lg:grid-cols-2 gap-5">
        {(data?.groups || []).map((g) => {
          const auc = g.active_auction;
          return (
            <div
              key={g.id}
              className={`rounded-2xl border p-6 flex flex-col justify-between bg-[#080F20]/95 ${
                auc?.status === "live"
                  ? "border-cyan-500/50"
                  : auc?.status === "paused"
                  ? "border-amber-500/40"
                  : "border-slate-800"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <span className="w-11 h-11 rounded-xl bg-blue-600/20 border border-blue-500/40 text-blue-300 font-mono font-bold text-xl flex items-center justify-center">
                      {g.group_code}
                    </span>
                    <div>
                      <h2 className="text-xl font-bold text-white leading-tight">{g.group_name}</h2>
                      <p className="text-xs font-mono text-slate-400 mt-0.5">
                        {g.current_category ? `${g.current_category.code}: ${g.current_category.name}` : "Standby"}
                      </p>
                    </div>
                  </div>
                  <StatusBadge status={g.status} />
                </div>

                {auc ? (
                  <div className="mt-6 rounded-xl bg-[#040814] border border-slate-800/90 p-5">
                    <div className="flex items-start justify-between gap-4">
                      <div>
                        <span className="text-[11px] font-mono uppercase tracking-wider text-cyan-400">
                          Lot #{auc.slot_number} • {auc.slots_remaining} slot(s) remaining
                        </span>
                        <h3 className="text-3xl font-bold text-white mt-1">{auc.product_name}</h3>
                      </div>
                      <LiveTimer
                        endsAt={auc.ends_at}
                        serverNow={auc.server_now}
                        status={auc.status}
                        secondsRemainingFallback={auc.seconds_remaining}
                        size="lg"
                      />
                    </div>
                    <div className="mt-5 grid grid-cols-2 gap-4 pt-4 border-t border-slate-800/80">
                      <div>
                        <span className="text-xs text-slate-500 uppercase tracking-wider">Highest Bid</span>
                        <div className="font-mono text-3xl font-bold text-cyan-300 tabular-nums mt-0.5">
                          {auc.current_highest_bid !== null ? `${auc.current_highest_bid} SC` : `${auc.base_price} SC`}
                        </div>
                        <span className="text-[11px] text-slate-500">
                          {auc.current_highest_bid !== null ? "Current Leading Offer" : "Opening Base Price"}
                        </span>
                      </div>
                      <div>
                        <span className="text-xs text-slate-500 uppercase tracking-wider">Leading Team</span>
                        <div className="text-2xl font-bold text-white truncate mt-1">
                          {auc.highest_bidder_team_name || "Awaiting Bids"}
                        </div>
                        {auc.extension_count > 0 && (
                          <span className="text-[11px] font-mono text-amber-300">
                            Anti-snipe extended ×{auc.extension_count}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="mt-6 rounded-xl bg-[#040814]/80 border border-dashed border-slate-800 p-8 text-center">
                    <p className="text-lg font-medium text-slate-400">
                      {g.status === "completed"
                        ? "All 8 Categories Completed"
                        : g.status === "awaiting_allocation"
                        ? "Category Complete — Awaiting Next Round"
                        : "Waiting for Next Lot"}
                    </p>
                  </div>
                )}
              </div>

              <div className="mt-5 flex items-center justify-between text-xs font-mono text-slate-400">
                <span>Categories: {g.completed_categories_count}/{g.total_categories}</span>
                <span>Remaining Teams: {g.teams_yet_to_purchase}/{g.total_teams}</span>
                <span>Group Volume: {g.total_spent} SC</span>
              </div>
            </div>
          );
        })}
      </main>

      {/* Bottom Recent Winners Ticker */}
      <footer className="border-t border-slate-800/80 bg-[#04070f] px-6 py-3">
        <div className="flex items-center gap-4 overflow-x-auto no-scrollbar">
          <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-400 shrink-0">
            <Trophy className="w-4 h-4" />
            Recent Winners
          </div>
          {data?.recent_winners.length ? (
            data.recent_winners.map((w) => (
              <div
                key={w.id}
                className="shrink-0 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs flex items-center gap-2"
              >
                <span className="font-mono font-bold text-cyan-400">G-{w.group_code}</span>
                <span className="text-white font-semibold">{w.team_name}</span>
                <span className="text-slate-500">won</span>
                <span className="text-blue-300 font-medium">{w.product_name}</span>
                <span className="font-mono text-emerald-400 font-bold">{w.winning_amount} SC</span>
              </div>
            ))
          ) : (
            <span className="text-xs text-slate-500">Winning announcements will appear here live as auctions close.</span>
          )}
        </div>
      </footer>
    </div>
  );
}
