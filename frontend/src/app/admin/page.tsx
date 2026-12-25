"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Clock,
  Pause,
  Play,
  SkipForward,
  Square,
  Users,
  Wallet,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useMarketWebSocket } from "@/lib/ws";
import { useToast } from "@/components/ui/ToastProvider";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { LiveTimer } from "@/components/LiveTimer";
import { StatusBadge } from "@/components/StatusBadge";
import type { GroupSnapshot } from "@/lib/types";

interface OverviewData {
  summary: {
    total_teams: number;
    total_groups: number;
    teams_per_group: number;
    total_categories: number;
    active_auction_rooms: number;
    completed_auctions: number;
    total_stack_coins_spent: number;
  };
  groups: GroupSnapshot[];
}

export default function AdminDashboardPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [confirmState, setConfirmState] = useState<{
    open: boolean;
    title: string;
    description: string;
    confirmLabel?: string;
    danger?: boolean;
    onConfirm: () => Promise<void>;
  }>({ open: false, title: "", description: "", onConfirm: async () => {} });
  const [busy, setBusy] = useState(false);
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      setData(await apiFetch<OverviewData>("/api/admin/overview"));
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useMarketWebSocket(
    "live",
    (event, payload) => {
      if (event === "presence_updated" && payload?.group_id != null) {
        setData((prev) =>
          prev
            ? {
                ...prev,
                groups: prev.groups.map((g) =>
                  g.id === payload.group_id ? { ...g, connected_teams: payload.connected_teams } : g
                ),
              }
            : prev
        );
        return;
      }
      if (["bid_placed", "auction_started", "auction_paused", "auction_resumed", "auction_extended", "auction_closed", "category_advanced", "group_updated", "event_reset"].includes(event)) {
        load();
      }
    },
    load
  );

  const runAction = async (path: string, body: any, successMsg: string) => {
    setBusy(true);
    try {
      await apiFetch(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      pushToast("Action Executed", successMsg, "success");
      await load();
    } catch (err) {
      pushToast("Operation Blocked", err instanceof ApiError ? err.message : "Failed", "error");
    } finally {
      setBusy(false);
      setConfirmState((s) => ({ ...s, open: false }));
    }
  };

  if (!data) return <div className="text-slate-400 text-sm py-12 text-center">Loading master overview...</div>;

  const { summary, groups } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Master Auction Dashboard</h1>
          <p className="text-sm text-slate-400 mt-0.5">Real-time control across all four independent auction rooms.</p>
        </div>
        <div className="flex items-center gap-2.5">
          {summary.total_teams === 0 && (
            <Link
              href="/admin/teams"
              className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold"
            >
              Generate 40 Teams →
            </Link>
          )}
          <Link
            href="/admin/control"
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold inline-flex items-center gap-1.5"
          >
            Full Control Console <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* Overview KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
        {[
          { label: "Total Teams", val: summary.total_teams },
          { label: "Total Groups", val: summary.total_groups },
          { label: "Teams / Group", val: summary.teams_per_group },
          { label: "Categories", val: summary.total_categories },
          { label: "Active Rooms", val: summary.active_auction_rooms, accent: "text-emerald-400" },
          { label: "Completed Lots", val: summary.completed_auctions },
          { label: "SC Spent", val: `${summary.total_stack_coins_spent}`, accent: "text-cyan-300" },
        ].map((k) => (
          <div key={k.label} className="panel p-4">
            <div className="text-[10px] font-mono uppercase tracking-wider text-slate-400">{k.label}</div>
            <div className={`font-mono text-2xl font-bold mt-1 tabular-nums ${k.accent || "text-white"}`}>
              {k.val}
            </div>
          </div>
        ))}
      </div>

      {/* 4 Live Group Monitoring Cards */}
      <div className="grid lg:grid-cols-2 gap-5">
        {groups.map((g) => {
          const auc = g.active_auction;
          return (
            <div key={g.id} className="panel p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-blue-600/20 border border-blue-500/40 text-blue-300 font-mono font-bold text-lg flex items-center justify-center">
                      {g.group_code}
                    </div>
                    <div>
                      <h2 className="text-lg font-bold text-white leading-tight">{g.group_name}</h2>
                      <p className="text-xs font-mono text-cyan-400 mt-0.5">
                        {g.current_category ? `${g.current_category.code}: ${g.current_category.name}` : "No Category"}
                      </p>
                    </div>
                  </div>
                  <StatusBadge status={g.status} />
                </div>

                {/* Group metrics */}
                <div className="grid grid-cols-3 gap-3 mt-4 text-xs">
                  <div className="p-2.5 rounded-lg bg-[#060B18] border border-slate-800/80">
                    <span className="text-slate-500 flex items-center gap-1"><Users className="w-3 h-3" /> Connected</span>
                    <div className="font-mono font-bold text-white mt-0.5">{g.connected_teams}/{g.total_teams}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#060B18] border border-slate-800/80">
                    <span className="text-slate-500">Categories</span>
                    <div className="font-mono font-bold text-white mt-0.5">{g.completed_categories_count}/{g.total_categories}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#060B18] border border-slate-800/80">
                    <span className="text-slate-500 flex items-center gap-1"><Wallet className="w-3 h-3" /> Pending</span>
                    <div className="font-mono font-bold text-amber-300 mt-0.5">{g.teams_yet_to_purchase} teams</div>
                  </div>
                </div>

                {/* Active Product */}
                {auc ? (
                  <div className="mt-4 p-3.5 rounded-xl bg-[#060B18] border border-slate-800 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-[11px] font-mono text-slate-400">
                        Lot #{auc.slot_number} • {auc.slots_remaining} left
                      </div>
                      <div className="text-base font-bold text-white truncate">{auc.product_name}</div>
                      <div className="text-xs font-mono text-cyan-300 mt-0.5">
                        {auc.current_highest_bid !== null
                          ? `${auc.current_highest_bid} SC by ${auc.highest_bidder_team_name}`
                          : `Base ${auc.base_price} SC (no bids)`}
                      </div>
                    </div>
                    <LiveTimer
                      endsAt={auc.ends_at}
                      serverNow={auc.server_now}
                      status={auc.status}
                      secondsRemainingFallback={auc.seconds_remaining}
                      size="sm"
                    />
                  </div>
                ) : (
                  <div className="mt-4 p-3.5 rounded-xl border border-dashed border-slate-800 text-center text-xs text-slate-500">
                    {g.status === "completed"
                      ? "All categories completed."
                      : g.teams_yet_to_purchase === 0 && g.total_teams > 0
                      ? "All teams acquired a product! Ready to advance category."
                      : "No active product lot running."}
                  </div>
                )}
              </div>

              {/* Controls */}
              <div className="mt-4 pt-4 border-t border-slate-800/80 flex flex-wrap gap-2">
                {!auc && g.status !== "completed" && (
                  <button
                    disabled={busy || g.total_teams === 0 || g.teams_yet_to_purchase === 0}
                    onClick={() =>
                      runAction("/api/auctions/control/start", { group_id: g.id }, `Started next lot in ${g.group_name}.`)
                    }
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                  >
                    <Play className="w-3.5 h-3.5" /> Start
                  </button>
                )}
                {auc?.status === "live" && (
                  <button
                    disabled={busy}
                    onClick={() =>
                      runAction(`/api/auctions/control/${g.id}/pause`, null, `${g.group_name} paused.`)
                    }
                    className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                  >
                    <Pause className="w-3.5 h-3.5" /> Pause
                  </button>
                )}
                {auc?.status === "paused" && (
                  <button
                    disabled={busy}
                    onClick={() =>
                      runAction(`/api/auctions/control/${g.id}/resume`, null, `${g.group_name} resumed.`)
                    }
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                  >
                    <Play className="w-3.5 h-3.5" /> Resume
                  </button>
                )}
                {auc && (
                  <>
                    <button
                      disabled={busy}
                      onClick={() =>
                        runAction(`/api/auctions/control/${g.id}/extend`, { seconds: 15 }, `Extended ${g.group_name} by +15s.`)
                      }
                      className="px-3 py-1.5 rounded-lg bg-blue-600/20 border border-blue-500/40 hover:bg-blue-600/30 text-blue-300 text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                    >
                      <Clock className="w-3.5 h-3.5" /> +15s
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        setConfirmState({
                          open: true,
                          title: `Close Auction in ${g.group_name}?`,
                          description: `Closing ${auc.product_name} now will immediately award it to the current highest bidder (if any) and deduct their Stack Coins.`,
                          confirmLabel: "Close Lot",
                          danger: true,
                          onConfirm: () =>
                            runAction(`/api/auctions/control/${g.id}/close`, null, `Closed lot in ${g.group_name}.`),
                        })
                      }
                      className="px-3 py-1.5 rounded-lg bg-rose-600/20 border border-rose-500/40 hover:bg-rose-600/30 text-rose-300 text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                    >
                      <Square className="w-3.5 h-3.5" /> Close
                    </button>
                  </>
                )}
                {!auc && g.status !== "completed" && g.total_teams > 0 && g.teams_yet_to_purchase === 0 && (
                  <button
                    disabled={busy}
                    onClick={() =>
                      setConfirmState({
                        open: true,
                        title: `Advance ${g.group_name} to Next Category?`,
                        description: `All teams have secured a product in ${g.current_category?.name}. Unlock the next sequential category for ${g.group_name}?`,
                        confirmLabel: "Unlock Next Category",
                        onConfirm: () =>
                          runAction(`/api/auctions/control/${g.id}/next-category`, null, `${g.group_name} advanced to next category.`),
                      })
                    }
                    className="px-3 py-1.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                  >
                    <SkipForward className="w-3.5 h-3.5" /> Next Category
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <ConfirmDialog
        open={confirmState.open}
        title={confirmState.title}
        description={confirmState.description}
        confirmLabel={confirmState.confirmLabel}
        danger={confirmState.danger}
        loading={busy}
        onConfirm={confirmState.onConfirm}
        onClose={() => setConfirmState((s) => ({ ...s, open: false }))}
      />
    </div>
  );
}
