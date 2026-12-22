"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Bell, CheckCircle2, Gavel, Layers, Wallet } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useMarketWebSocket } from "@/lib/ws";
import { useToast } from "@/components/ui/ToastProvider";
import { LiveTimer } from "@/components/LiveTimer";
import { StatusBadge } from "@/components/StatusBadge";
import type { TeamDashboardData } from "@/lib/types";

export default function TeamDashboardPage() {
  const [data, setData] = useState<TeamDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const { refreshUser } = useAuth();
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const res = await apiFetch<TeamDashboardData>("/api/team/dashboard");
      setData(res);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useMarketWebSocket(
    "live",
    (event, payload) => {
      if (event === "notification" && payload?.title) {
        pushToast(payload.title, payload.message, payload.severity || "info");
      }
      if (["bid_placed", "auction_started", "auction_paused", "auction_resumed", "auction_extended", "auction_closed", "category_advanced", "group_updated"].includes(event)) {
        load();
        if (event === "auction_closed" || event === "group_updated") refreshUser();
      }
    },
    load
  );

  if (loading || !data) {
    return <div className="text-slate-400 text-sm py-12 text-center">Loading dashboard...</div>;
  }

  const { team, group, stack_slots, notifications } = data;
  const auc = group.active_auction;
  const progressPct = team.total_categories > 0 ? Math.round((team.purchased_count / team.total_categories) * 100) : 0;

  return (
    <div className="space-y-6">
      {/* Header Strip */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <div className="text-xs font-mono text-cyan-400 uppercase tracking-wider">
            {team.group_name} • Team {team.team_code}
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-white tracking-tight mt-0.5">{team.team_name}</h1>
        </div>
        <Link
          href="/team/auction"
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold text-sm transition-colors self-start sm:self-auto"
        >
          <Gavel className="w-4 h-4" />
          Open Live Auction Room
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="panel p-4">
          <div className="flex items-center justify-between text-xs text-slate-400 uppercase tracking-wider">
            Available SC <Wallet className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="font-mono text-2xl font-bold text-emerald-300 tabular-nums mt-1.5">
            {team.wallet_balance} SC
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Starting: {team.starting_budget} SC</div>
        </div>
        <div className="panel p-4">
          <div className="text-xs text-slate-400 uppercase tracking-wider">Total Spent</div>
          <div className="font-mono text-2xl font-bold text-white tabular-nums mt-1.5">
            {team.total_spent} SC
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Committed to won stacks</div>
        </div>
        <div className="panel p-4">
          <div className="text-xs text-slate-400 uppercase tracking-wider">Current Category</div>
          <div className="text-lg font-bold text-cyan-300 mt-1.5 truncate">
            {group.current_category ? group.current_category.code : "Complete"}
          </div>
          <div className="text-[11px] text-slate-400 mt-1 truncate">
            {group.current_category ? group.current_category.name : "All 8 stacks finished"}
          </div>
        </div>
        <div className="panel p-4">
          <div className="flex items-center justify-between text-xs text-slate-400 uppercase tracking-wider">
            Stacks Acquired <Layers className="w-4 h-4 text-violet-400" />
          </div>
          <div className="font-mono text-2xl font-bold text-white tabular-nums mt-1.5">
            {team.purchased_count}/{team.total_categories}
          </div>
          <div className="mt-2 h-1.5 rounded-full bg-slate-800 overflow-hidden">
            <div className="h-full bg-cyan-400 transition-all" style={{ width: `${progressPct}%` }} />
          </div>
        </div>
      </div>

      {/* Main Split: Live Auction Card + Notifications */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 panel p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Gavel className="w-4 h-4 text-cyan-400" />
              Current Auction in {group.group_name}
            </h2>
            <StatusBadge status={auc?.status || group.status} />
          </div>

          {auc ? (
            <div className="rounded-xl bg-[#060B18] border border-slate-800 p-5">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                <div>
                  <span className="font-mono text-xs text-cyan-400">
                    {auc.category_code}: {auc.category_name} • Lot #{auc.slot_number}
                  </span>
                  <h3 className="text-2xl font-bold text-white mt-1">{auc.product_name}</h3>
                  <p className="text-sm text-slate-400 mt-1">{auc.product_description}</p>
                </div>
                <LiveTimer
                  endsAt={auc.ends_at}
                  serverNow={auc.server_now}
                  status={auc.status}
                  secondsRemainingFallback={auc.seconds_remaining}
                  size="lg"
                />
              </div>
              <div className="grid grid-cols-3 gap-4 mt-5 pt-4 border-t border-slate-800/80">
                <div>
                  <div className="text-xs text-slate-500">Current Bid</div>
                  <div className="font-mono text-xl font-bold text-cyan-300">
                    {auc.current_highest_bid !== null ? `${auc.current_highest_bid} SC` : `${auc.base_price} SC`}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-slate-500">Highest Bidder</div>
                  <div className="text-sm font-semibold text-white mt-1 truncate">
                    {auc.highest_bidder_team_name || "No bids yet"}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-slate-500">Slots Left</div>
                  <div className="font-mono text-xl font-bold text-white">
                    {auc.slots_remaining}/{auc.total_slots}
                  </div>
                </div>
              </div>
              <div className="mt-5 flex justify-end">
                <Link
                  href="/team/auction"
                  className="px-5 py-2.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-sm transition-colors inline-flex items-center gap-2"
                >
                  Place Bid in Live Room <ArrowRight className="w-4 h-4" />
                </Link>
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-800 bg-[#060B18]/60 p-10 text-center">
              <p className="text-slate-300 font-medium">
                {team.has_purchased_current_category
                  ? "You have already secured your technology for this category."
                  : "Waiting for the administrator to open the next product lot."}
              </p>
              <p className="text-xs text-slate-500 mt-1.5">
                {group.teams_yet_to_purchase} team(s) remaining in {group.current_category?.name || "this event"}.
              </p>
            </div>
          )}

          {/* Purchased Stack Preview Grid */}
          <div className="mt-6">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-slate-200">Your 8-Category Stack Progress</h3>
              <Link href="/team/stacks" className="text-xs text-cyan-400 hover:text-cyan-300">
                View All Details →
              </Link>
            </div>
            <div className="grid sm:grid-cols-2 md:grid-cols-4 gap-3">
              {stack_slots.map((s) => (
                <div
                  key={s.category_id}
                  className={`p-3 rounded-lg border text-xs ${
                    s.status === "purchased"
                      ? "bg-emerald-500/10 border-emerald-500/35"
                      : s.status === "current"
                      ? "bg-blue-500/10 border-blue-500/40"
                      : "bg-[#060B18] border-slate-800/80"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[10px] text-slate-400">{s.code}</span>
                    {s.status === "purchased" && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
                  </div>
                  <div className="font-semibold text-slate-200 mt-1 truncate">{s.name}</div>
                  {s.purchase ? (
                    <div className="mt-1.5 flex items-center justify-between">
                      <span className="text-emerald-300 font-medium truncate pr-1">{s.purchase.product_name}</span>
                      <span className="font-mono text-emerald-400 shrink-0">{s.purchase.winning_amount}</span>
                    </div>
                  ) : (
                    <div className="mt-1.5 text-slate-500">
                      {s.status === "current" ? "Active round" : `Base ${s.base_price} SC`}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Notifications Panel */}
        <div className="panel p-5 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Bell className="w-4 h-4 text-cyan-400" />
              Activity Feed
            </h2>
            <span className="text-[11px] font-mono text-slate-500">{notifications.length} recent</span>
          </div>
          <div className="space-y-2.5 max-h-[480px] overflow-y-auto pr-1">
            {notifications.length ? (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className="p-3 rounded-lg bg-[#060B18] border border-slate-800/80 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`font-semibold ${
                        n.severity === "success"
                          ? "text-emerald-300"
                          : n.severity === "warning"
                          ? "text-amber-300"
                          : n.severity === "error"
                          ? "text-rose-300"
                          : "text-cyan-300"
                      }`}
                    >
                      {n.title}
                    </span>
                  </div>
                  <p className="text-slate-400 mt-1 leading-snug">{n.message}</p>
                </div>
              ))
            ) : (
              <div className="text-center text-xs text-slate-500 py-8">No notifications yet.</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
