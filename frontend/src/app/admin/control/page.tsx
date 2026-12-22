"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Gavel, Pause, Play, Settings2, SkipForward, Square, UserCheck, Clock } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useMarketWebSocket } from "@/lib/ws";
import { useToast } from "@/components/ui/ToastProvider";
import { LiveTimer } from "@/components/LiveTimer";
import { StatusBadge } from "@/components/StatusBadge";
import type { GroupSnapshot } from "@/lib/types";

interface EventConfig {
  min_bid_increment: number;
  auction_duration_seconds: number;
  extension_seconds: number;
  anti_snipe_enabled: boolean;
  anti_snipe_window_seconds: number;
  anti_snipe_extend_seconds: number;
}

export default function AdminAuctionControlPage() {
  const [groups, setGroups] = useState<GroupSnapshot[]>([]);
  const [settings, setSettings] = useState<EventConfig | null>(null);
  const [selectedProduct, setSelectedProduct] = useState<Record<number, string>>({});
  const [alloc, setAlloc] = useState({ group_id: "", team_id: "", product_id: "", price: "", reason: "Controlled final allocation" });
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const ov = await apiFetch<{ groups: GroupSnapshot[]; settings: EventConfig }>("/api/admin/overview");
      setGroups(ov.groups);
      setSettings(ov.settings);
      setAlloc((prev) => (!prev.group_id && ov.groups.length > 0 ? { ...prev, group_id: String(ov.groups[0].id) } : prev));
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useMarketWebSocket("live", () => load(), load);

  const act = async (path: string, body: any, msg: string) => {
    try {
      await apiFetch(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      pushToast("Control Executed", msg, "success");
      load();
    } catch (err) {
      pushToast("Blocked", err instanceof ApiError ? err.message : "Failed", "error");
    }
  };

  const saveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    try {
      await apiFetch("/api/admin/settings", { method: "PUT", body: JSON.stringify(settings) });
      pushToast("Settings Saved", "Auction timer and anti-sniping parameters updated.", "success");
    } catch (err) {
      pushToast("Error", err instanceof ApiError ? err.message : "Failed", "error");
    }
  };

  const handleAllocate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/auctions/control/allocate", {
        method: "POST",
        body: JSON.stringify({
          group_id: Number(alloc.group_id),
          team_id: Number(alloc.team_id),
          product_id: Number(alloc.product_id),
          price: Number(alloc.price),
          reason: alloc.reason,
        }),
      });
      pushToast("Allocation Complete", "Product awarded and wallet debited with audit log.", "success");
      load();
    } catch (err) {
      pushToast("Allocation Blocked", err instanceof ApiError ? err.message : "Failed", "error");
    }
  };

  const activeAllocGroup = groups.find((g) => String(g.id) === alloc.group_id);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
          <Gavel className="w-6 h-6 text-cyan-400" />
          Auction Control Console
        </h1>
        <p className="text-sm text-slate-400 mt-0.5">Select specific products per room, configure anti-sniping, or run controlled final allocation.</p>
      </div>

      {/* Global Timer & Anti-Snipe Settings */}
      {settings && (
        <form onSubmit={saveSettings} className="panel p-5">
          <div className="flex items-center gap-2 text-sm font-bold text-white mb-3">
            <Settings2 className="w-4 h-4 text-cyan-400" />
            Global Auction Engine Settings
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end text-xs">
            <label className="text-slate-400">
              Duration (sec)
              <input
                type="number"
                min={10}
                value={settings.auction_duration_seconds}
                onChange={(e) => setSettings({ ...settings, auction_duration_seconds: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
              />
            </label>
            <label className="text-slate-400">
              Min Increment (SC)
              <input
                type="number"
                min={1}
                value={settings.min_bid_increment}
                onChange={(e) => setSettings({ ...settings, min_bid_increment: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
              />
            </label>
            <label className="text-slate-400">
              Extend Step (sec)
              <input
                type="number"
                min={5}
                value={settings.extension_seconds}
                onChange={(e) => setSettings({ ...settings, extension_seconds: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
              />
            </label>
            <label className="text-slate-400">
              Anti-Snipe Extend (s)
              <input
                type="number"
                min={1}
                value={settings.anti_snipe_extend_seconds}
                onChange={(e) => setSettings({ ...settings, anti_snipe_extend_seconds: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
              />
            </label>
            <label className="flex items-center gap-2 text-slate-300 pb-2 cursor-pointer">
              <input
                type="checkbox"
                checked={settings.anti_snipe_enabled}
                onChange={(e) => setSettings({ ...settings, anti_snipe_enabled: e.target.checked })}
              />
              Anti-Sniping Enabled
            </label>
            <button type="submit" className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold">
              Save Settings
            </button>
          </div>
        </form>
      )}

      {/* Per-Group Detailed Product Launcher */}
      <div className="grid lg:grid-cols-2 gap-5">
        {groups.map((g) => {
          const auc = g.active_auction;
          const availProds = g.category_products.filter((p) => p.remaining_slots > 0);
          return (
            <div key={g.id} className="panel p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold text-white">{g.group_name}</h2>
                  <p className="text-xs font-mono text-cyan-400">
                    {g.current_category ? `${g.current_category.code}: ${g.current_category.name}` : "All Done"}
                  </p>
                </div>
                <StatusBadge status={g.status} />
              </div>

              {auc ? (
                <div className="p-4 rounded-lg bg-[#060B18] border border-slate-800 space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="text-base font-bold text-white">{auc.product_name} (Lot #{auc.slot_number})</div>
                      <div className="text-xs font-mono text-cyan-300">
                        {auc.current_highest_bid !== null
                          ? `${auc.current_highest_bid} SC — ${auc.highest_bidder_team_name}`
                          : `Opening ${auc.base_price} SC`}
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
                  <div className="flex flex-wrap gap-2">
                    {auc.status === "live" ? (
                      <button
                        onClick={() => act(`/api/auctions/control/${g.id}/pause`, null, "Paused")}
                        className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-white text-xs font-semibold inline-flex items-center gap-1"
                      >
                        <Pause className="w-3.5 h-3.5" /> Pause
                      </button>
                    ) : (
                      <button
                        onClick={() => act(`/api/auctions/control/${g.id}/resume`, null, "Resumed")}
                        className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1"
                      >
                        <Play className="w-3.5 h-3.5" /> Resume
                      </button>
                    )}
                    <button
                      onClick={() => act(`/api/auctions/control/${g.id}/extend`, { seconds: settings?.extension_seconds || 15 }, "Extended timer")}
                      className="px-3 py-1.5 rounded bg-blue-600/25 border border-blue-500/40 text-blue-300 text-xs font-semibold inline-flex items-center gap-1"
                    >
                      <Clock className="w-3.5 h-3.5" /> +{settings?.extension_seconds || 15}s
                    </button>
                    <button
                      onClick={() => act(`/api/auctions/control/${g.id}/close`, null, "Closed auction lot")}
                      className="px-3 py-1.5 rounded bg-rose-600/25 border border-rose-500/40 text-rose-300 text-xs font-semibold inline-flex items-center gap-1"
                    >
                      <Square className="w-3.5 h-3.5" /> Close Lot
                    </button>
                  </div>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="flex gap-2">
                    <select
                      value={selectedProduct[g.id] || ""}
                      onChange={(e) => setSelectedProduct({ ...selectedProduct, [g.id]: e.target.value })}
                      className="flex-1 px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-xs text-white"
                    >
                      <option value="">Auto-select next available product</option>
                      {availProds.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.product_name} (Base {p.base_price} SC • {p.remaining_slots} left)
                        </option>
                      ))}
                    </select>
                    <button
                      disabled={g.status === "completed" || g.teams_yet_to_purchase === 0 || g.total_teams === 0}
                      onClick={() =>
                        act(
                          "/api/auctions/control/start",
                          {
                            group_id: g.id,
                            product_id: selectedProduct[g.id] ? Number(selectedProduct[g.id]) : null,
                          },
                          `Opened lot in ${g.group_name}`
                        )
                      }
                      className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1 disabled:opacity-40"
                    >
                      <Play className="w-3.5 h-3.5" /> Start Lot
                    </button>
                  </div>
                  {g.teams_yet_to_purchase === 0 && g.total_teams > 0 && g.status !== "completed" && (
                    <button
                      onClick={() => act(`/api/auctions/control/${g.id}/next-category`, null, "Advanced to next category")}
                      className="w-full py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold inline-flex items-center justify-center gap-1.5"
                    >
                      <SkipForward className="w-4 h-4" /> Unlock Next Category
                    </button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Controlled Allocation Panel */}
      <form onSubmit={handleAllocate} className="panel p-5">
        <div className="flex items-center gap-2 text-sm font-bold text-white mb-1">
          <UserCheck className="w-4 h-4 text-violet-400" />
          Controlled Final Allocation (Audited)
        </div>
        <p className="text-xs text-slate-400 mb-4">
          If any team has not acquired a product after normal bidding closes, assign an available slot explicitly with recorded transaction and audit log.
        </p>
        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end text-xs">
          <label className="text-slate-400">
            Group
            <select
              value={alloc.group_id}
              onChange={(e) => setAlloc({ ...alloc, group_id: e.target.value, team_id: "", product_id: "" })}
              className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 text-white"
            >
              {groups.map((g) => (
                <option key={g.id} value={g.id}>{g.group_name}</option>
              ))}
            </select>
          </label>
          <label className="text-slate-400">
            Unpurchased Team
            <select
              required
              value={alloc.team_id}
              onChange={(e) => setAlloc({ ...alloc, team_id: e.target.value })}
              className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 text-white"
            >
              <option value="">Select team...</option>
              {(activeAllocGroup?.unpurchased_teams || []).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.team_code} — {t.team_name} ({t.wallet_balance} SC)
                </option>
              ))}
            </select>
          </label>
          <label className="text-slate-400">
            Available Product
            <select
              required
              value={alloc.product_id}
              onChange={(e) => {
                const prod = activeAllocGroup?.category_products.find((p) => String(p.id) === e.target.value);
                setAlloc({ ...alloc, product_id: e.target.value, price: prod ? String(prod.base_price) : alloc.price });
              }}
              className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 text-white"
            >
              <option value="">Select product...</option>
              {(activeAllocGroup?.category_products || [])
                .filter((p) => p.remaining_slots > 0)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.product_name} ({p.remaining_slots} left)
                  </option>
                ))}
            </select>
          </label>
          <label className="text-slate-400">
            Price (SC)
            <input
              required
              type="number"
              min={0}
              value={alloc.price}
              onChange={(e) => setAlloc({ ...alloc, price: e.target.value })}
              className="mt-1 w-full px-3 py-2 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
            />
          </label>
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white font-semibold"
          >
            Allocate & Debit
          </button>
        </div>
      </form>
    </div>
  );
}
