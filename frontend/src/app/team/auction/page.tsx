"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Gavel, ShieldAlert, Sparkles, TrendingUp, Users, Wallet } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useMarketWebSocket } from "@/lib/ws";
import { useToast } from "@/components/ui/ToastProvider";
import { LiveTimer } from "@/components/LiveTimer";
import { StatusBadge } from "@/components/StatusBadge";
import type { TeamDashboardData } from "@/lib/types";

export default function LiveAuctionRoomPage() {
  const [data, setData] = useState<TeamDashboardData | null>(null);
  const [bidAmount, setBidAmount] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const { refreshUser } = useAuth();
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const res = await apiFetch<TeamDashboardData>("/api/team/dashboard");
      setData(res);
      if (res.group.active_auction) {
        setBidAmount((prev) => {
          const min = res.group.active_auction!.min_next_bid;
          if (!prev || Number(prev) < min) return String(min);
          return prev;
        });
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const wsConnected = useMarketWebSocket(
    "live",
    (event, payload) => {
      if (event === "notification" && payload?.title) {
        pushToast(payload.title, payload.message, payload.severity || "info");
      }
      if (event === "bid_placed" && payload?.anti_snipe_triggered) {
        pushToast("Anti-Snipe Activated", "Timer extended to keep bidding fair!", "warning");
      }
      if (["bid_placed", "auction_started", "auction_paused", "auction_resumed", "auction_extended", "auction_closed", "category_advanced", "group_updated"].includes(event)) {
        load();
        if (event === "auction_closed" || event === "group_updated") refreshUser();
      }
    },
    load
  );

  if (!data) {
    return <div className="text-slate-400 text-sm py-12 text-center">Connecting to auction room...</div>;
  }

  const { team, group } = data;
  const auc = group.active_auction;
  const isLeading = auc ? auc.highest_bidder_team_id === team.id : false;
  const alreadyOwnedCategory = team.has_purchased_current_category;

  const submitBid = async (customAmount?: number) => {
    if (!auc) return;
    const amount = customAmount ?? Number(bidAmount);
    if (!Number.isFinite(amount) || amount <= 0) {
      setErrorMsg("Enter a valid positive Stack Coin amount.");
      return;
    }
    setSubmitting(true);
    setErrorMsg(null);
    try {
      const idempKey = `${team.id}-${auc.id}-${amount}-${Date.now()}`;
      await apiFetch(`/api/auctions/${auc.id}/bid`, {
        method: "POST",
        body: JSON.stringify({ amount, idempotency_key: idempKey }),
      });
      pushToast("Bid Accepted!", `You hold the highest bid at ${amount} SC.`, "success");
      await load();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Bid rejected by server.";
      setErrorMsg(msg);
      pushToast("Bid Rejected", msg, "error");
    } finally {
      setSubmitting(false);
    }
  };

  const canBid =
    Boolean(auc) &&
    auc!.status === "live" &&
    !alreadyOwnedCategory &&
    !isLeading &&
    team.wallet_balance >= (auc?.min_next_bid ?? 0);

  return (
    <div className="space-y-6">
      {/* Room Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-xs font-mono text-cyan-400 uppercase tracking-wider">
            <span>{group.group_name} Auction Room</span>
            <span className="text-slate-600">•</span>
            <span>{group.current_category?.code}: {group.current_category?.name}</span>
          </div>
          <h1 className="text-2xl font-bold text-white tracking-tight mt-0.5">Live Bidding Terminal</h1>
        </div>
        <div className="flex items-center gap-3">
          <div className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs font-mono text-slate-300 flex items-center gap-1.5">
            <Users className="w-3.5 h-3.5 text-cyan-400" />
            {group.teams_yet_to_purchase}/{group.total_teams} teams remaining
          </div>
          <StatusBadge status={wsConnected ? (auc?.status || group.status) : "paused"} />
        </div>
      </div>

      {/* Category Already Won Banner */}
      {alreadyOwnedCategory && (
        <div className="p-4 rounded-xl border border-emerald-500/40 bg-emerald-500/10 flex items-center gap-3 text-emerald-200 text-sm">
          <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
          <div>
            <strong>Category Completed for Your Team!</strong> You have already purchased your technology in{" "}
            {group.current_category?.name}. You can watch live until the next category opens.
          </div>
        </div>
      )}

      {/* Main Bidding Grid */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-5">
          {auc ? (
            <div className="panel-elevated p-6">
              {/* Lot Header */}
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 pb-5 border-b border-slate-800">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                      LOT #{auc.slot_number}
                    </span>
                    <span className="font-mono text-xs text-slate-400">
                      Available Slots: {auc.slots_remaining} of {auc.total_slots}
                    </span>
                    {auc.anti_snipe_enabled && (
                      <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-violet-500/15 text-violet-300 border border-violet-500/30">
                        ANTI-SNIPE +{auc.anti_snipe_extend_seconds}s
                      </span>
                    )}
                  </div>
                  <h2 className="text-3xl font-bold text-white mt-2">{auc.product_name}</h2>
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

              {/* Price Ticker Strip */}
              <div className="grid sm:grid-cols-3 gap-4 py-5 border-b border-slate-800">
                <div className="p-4 rounded-xl bg-[#060B18] border border-slate-800">
                  <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">Base Price</div>
                  <div className="font-mono text-2xl font-bold text-slate-200 tabular-nums mt-1">
                    {auc.base_price} SC
                  </div>
                </div>
                <div className="p-4 rounded-xl bg-cyan-500/10 border border-cyan-500/30">
                  <div className="text-[11px] uppercase tracking-wider text-cyan-300 font-semibold flex items-center gap-1">
                    <TrendingUp className="w-3.5 h-3.5" /> Current Highest Bid
                  </div>
                  <div className="font-mono text-3xl font-bold text-cyan-300 tabular-nums mt-1">
                    {auc.current_highest_bid !== null ? `${auc.current_highest_bid} SC` : "No Bids"}
                  </div>
                </div>
                <div className="p-4 rounded-xl bg-[#060B18] border border-slate-800">
                  <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">Highest Bidder</div>
                  <div className={`text-lg font-bold mt-1.5 truncate ${isLeading ? "text-emerald-400" : "text-white"}`}>
                    {auc.highest_bidder_team_name
                      ? isLeading
                        ? `${auc.highest_bidder_team_name} (YOU)`
                        : auc.highest_bidder_team_name
                      : "Awaiting First Bid"}
                  </div>
                </div>
              </div>

              {/* Bidding Controls */}
              <div className="pt-5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs mb-3">
                  <span className="text-slate-400">
                    Minimum Next Bid: <strong className="font-mono text-white">{auc.min_next_bid} SC</strong>{" "}
                    <span className="text-slate-500">(increment +{auc.min_increment} SC)</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-emerald-300 font-mono font-semibold">
                    <Wallet className="w-3.5 h-3.5" />
                    Your Balance: {team.wallet_balance} SC
                  </span>
                </div>

                {/* Quick Increment Buttons */}
                <div className="flex flex-wrap gap-2 mb-3">
                  {[0, auc.min_increment, auc.min_increment * 2, auc.min_increment * 5].map((delta) => {
                    const target = auc.min_next_bid + delta;
                    const disabled = target > team.wallet_balance || !canBid;
                    return (
                      <button
                        key={delta}
                        type="button"
                        disabled={disabled}
                        onClick={() => setBidAmount(String(target))}
                        className="px-3 py-1.5 rounded-lg bg-slate-800/90 hover:bg-slate-700 border border-slate-700 font-mono text-xs font-semibold text-cyan-300 disabled:opacity-40 transition-colors"
                      >
                        {delta === 0 ? `Min (${target})` : `${target} SC (+${delta})`}
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-col sm:flex-row gap-3">
                  <input
                    type="number"
                    min={auc.min_next_bid}
                    max={team.wallet_balance}
                    value={bidAmount}
                    onChange={(e) => setBidAmount(e.target.value)}
                    disabled={!canBid || submitting}
                    className="flex-1 px-4 py-3.5 rounded-xl bg-[#040814] border border-slate-700 focus:border-cyan-500 focus:outline-none font-mono text-xl font-bold text-white tabular-nums disabled:opacity-50"
                  />
                  <button
                    onClick={() => submitBid()}
                    disabled={!canBid || submitting}
                    className={`px-10 py-3.5 rounded-xl font-bold text-base tracking-wide transition-all inline-flex items-center justify-center gap-2 ${
                      isLeading
                        ? "bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 cursor-not-allowed"
                        : canBid
                        ? "bg-cyan-500 hover:bg-cyan-400 text-slate-950 shadow-lg"
                        : "bg-slate-800 text-slate-500 cursor-not-allowed"
                    }`}
                  >
                    <Gavel className="w-5 h-5" />
                    {submitting
                      ? "BIDDING..."
                      : isLeading
                      ? "YOU LEAD"
                      : alreadyOwnedCategory
                      ? "ALREADY WON"
                      : auc.status === "paused"
                      ? "PAUSED"
                      : "BID NOW"}
                  </button>
                </div>

                {errorMsg && (
                  <div className="mt-3 p-3 rounded-lg bg-rose-500/10 border border-rose-500/40 text-rose-300 text-xs flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 shrink-0" />
                    {errorMsg}
                  </div>
                )}

                {team.wallet_balance < auc.min_next_bid && !alreadyOwnedCategory && !isLeading && (
                  <div className="mt-3 p-3 rounded-lg bg-amber-500/10 border border-amber-500/40 text-amber-300 text-xs">
                    Your available balance ({team.wallet_balance} SC) is below the minimum next bid ({auc.min_next_bid} SC).
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="panel p-14 text-center">
              <Sparkles className="w-8 h-8 text-cyan-400 mx-auto mb-3 opacity-70" />
              <h2 className="text-xl font-bold text-white">No Active Lot Open</h2>
              <p className="text-sm text-slate-400 mt-2 max-w-md mx-auto">
                Stay on this screen. As soon as the administrator launches the next product in {group.group_name}, it will appear here automatically in real time.
              </p>
            </div>
          )}

          {/* Category Product Lineup */}
          <div className="panel p-5">
            <h3 className="text-sm font-bold text-white mb-3">
              Products in {group.current_category?.code}: {group.current_category?.name}
            </h3>
            <div className="grid sm:grid-cols-2 gap-3">
              {group.category_products.map((p) => {
                const isLiveProd = auc?.product_id === p.id;
                return (
                  <div
                    key={p.id}
                    className={`p-3 rounded-lg border flex items-center justify-between gap-2 ${
                      isLiveProd
                        ? "bg-cyan-500/10 border-cyan-500/50"
                        : p.remaining_slots === 0
                        ? "bg-slate-900/50 border-slate-800/50 opacity-50"
                        : "bg-[#060B18] border-slate-800"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-white truncate flex items-center gap-2">
                        {p.product_name}
                        {isLiveProd && <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-300">LIVE</span>}
                      </div>
                      <div className="text-[11px] font-mono text-slate-500">Base {p.base_price} SC</div>
                    </div>
                    <div className="text-right font-mono text-xs shrink-0">
                      <span className={p.remaining_slots > 0 ? "text-emerald-400 font-bold" : "text-slate-500"}>
                        {p.remaining_slots}/{p.available_slots}
                      </span>
                      <div className="text-[10px] text-slate-500">slots left</div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Live Bid Tape */}
        <div className="panel p-5">
          <h3 className="text-sm font-bold text-white mb-4">Live Bid Order Tape</h3>
          {auc && auc.recent_bids.length > 0 ? (
            <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
              {auc.recent_bids.map((b, idx) => (
                <div
                  key={b.id}
                  className={`p-3 rounded-lg border flex items-center justify-between text-xs ${
                    idx === 0
                      ? "bg-cyan-500/10 border-cyan-500/40"
                      : "bg-[#060B18] border-slate-800"
                  }`}
                >
                  <div>
                    <div className="font-semibold text-white">
                      {b.team_name}{" "}
                      {b.team_id === team.id && <span className="text-cyan-400 font-mono text-[10px]">(YOU)</span>}
                    </div>
                    <div className="font-mono text-[10px] text-slate-500 mt-0.5">{b.team_code}</div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-sm font-bold text-cyan-300">{b.bid_amount} SC</div>
                    <StatusBadge status={b.status} />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center text-xs text-slate-500 py-10">
              Bids placed on the current lot will stream live here.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
