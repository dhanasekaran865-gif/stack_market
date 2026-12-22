"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, BarChart3, Download, FileSpreadsheet, FileText, RotateCcw, ShieldCheck } from "lucide-react";
import { apiFetch, ApiError, downloadFile } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";

interface ReportsPayload {
  summary: {
    total_teams: number;
    total_groups: number;
    completed_auctions: number;
    total_stack_coins_spent: number;
    total_bids: number;
    total_purchases: number;
  };
  teams: {
    team_code: string;
    team_name: string;
    group_name: string;
    starting_budget: number;
    total_expenditure: number;
    remaining_balance: number;
    purchased_count: number;
    total_categories: number;
    completion_status: string;
  }[];
  groups: {
    group_name: string;
    status: string;
    total_teams: number;
    completed_categories_count: number;
    completed_auctions: number;
    total_expenditure: number;
  }[];
}

interface AuditEntry {
  id: number;
  admin_username: string;
  action: string;
  target_type: string;
  target_id: string;
  details: Record<string, any>;
  timestamp: string;
}

export default function AdminReportsPage() {
  const [data, setData] = useState<ReportsPayload | null>(null);
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [resetPhrase, setResetPhrase] = useState("");
  const [keepTeams, setKeepTeams] = useState(true);
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const [rep, aud] = await Promise.all([
        apiFetch<ReportsPayload>("/api/admin/reports/summary"),
        apiFetch<AuditEntry[]>("/api/admin/audit-logs?limit=50"),
      ]);
      setData(rep);
      setLogs(aud);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleExport = async (kind: "csv" | "excel" | "pdf") => {
    const ext = kind === "excel" ? "xlsx" : kind;
    try {
      await downloadFile(`/api/admin/reports/export/${kind}`, `stack_market_report.${ext}`);
      pushToast("Export Ready", `Downloaded ${kind.toUpperCase()} report.`, "success");
    } catch {
      pushToast("Export Failed", "Unable to generate export file.", "error");
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/admin/event/reset", {
        method: "POST",
        body: JSON.stringify({
          confirmation_phrase: resetPhrase,
          keep_teams: keepTeams,
          reset_balances: true,
        }),
      });
      setResetPhrase("");
      pushToast("Event Reset", "Auction records cleared and logged in audit trail.", "warning");
      load();
    } catch (err) {
      pushToast("Reset Rejected", err instanceof ApiError ? err.message : "Failed", "error");
    }
  };

  if (!data) return <div className="text-slate-400 text-sm py-12 text-center">Generating live reports...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
            <BarChart3 className="w-6 h-6 text-cyan-400" />
            Reports, Exports & Audit Trail
          </h1>
          <p className="text-sm text-slate-400 mt-0.5">Live reconciliation derived directly from database transactions.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => handleExport("csv")}
            className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-semibold text-white inline-flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5 text-cyan-400" /> CSV
          </button>
          <button
            onClick={() => handleExport("excel")}
            className="px-3.5 py-2 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-xs font-semibold text-emerald-300 inline-flex items-center gap-1.5"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" /> Excel (.xlsx)
          </button>
          <button
            onClick={() => handleExport("pdf")}
            className="px-3.5 py-2 rounded-lg bg-rose-600/20 hover:bg-rose-600/30 border border-rose-500/40 text-xs font-semibold text-rose-300 inline-flex items-center gap-1.5"
          >
            <FileText className="w-3.5 h-3.5" /> PDF
          </button>
        </div>
      </div>

      {/* Group Summary */}
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {data.groups.map((g) => (
          <div key={g.group_name} className="panel p-4">
            <div className="font-bold text-white">{g.group_name}</div>
            <div className="mt-2 space-y-1 text-xs font-mono text-slate-400">
              <div className="flex justify-between"><span>Teams:</span><span className="text-white">{g.total_teams}</span></div>
              <div className="flex justify-between"><span>Completed Lots:</span><span className="text-white">{g.completed_auctions}</span></div>
              <div className="flex justify-between"><span>Categories Done:</span><span className="text-cyan-400">{g.completed_categories_count}/8</span></div>
              <div className="flex justify-between"><span>Expenditure:</span><span className="text-emerald-400 font-bold">{g.total_expenditure} SC</span></div>
            </div>
          </div>
        ))}
      </div>

      {/* Team-wise Report */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-800 text-sm font-bold text-white">Team-Wise Report</div>
        <div className="overflow-x-auto max-h-80">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#060B18] text-slate-400 font-mono uppercase sticky top-0">
              <tr>
                <th className="px-4 py-2.5">Team ID</th>
                <th className="px-4 py-2.5">Team Name</th>
                <th className="px-4 py-2.5">Group</th>
                <th className="px-4 py-2.5 text-right">Budget</th>
                <th className="px-4 py-2.5 text-right">Spent</th>
                <th className="px-4 py-2.5 text-right">Balance</th>
                <th className="px-4 py-2.5 text-center">Stacks</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.teams.map((t) => (
                <tr key={t.team_code} className="hover:bg-slate-800/25">
                  <td className="px-4 py-2 font-mono text-cyan-400 font-bold">{t.team_code}</td>
                  <td className="px-4 py-2 text-white">{t.team_name}</td>
                  <td className="px-4 py-2 text-slate-400">{t.group_name}</td>
                  <td className="px-4 py-2 font-mono text-right text-slate-300">{t.starting_budget} SC</td>
                  <td className="px-4 py-2 font-mono text-right text-amber-300">{t.total_expenditure} SC</td>
                  <td className="px-4 py-2 font-mono text-right text-emerald-300 font-bold">{t.remaining_balance} SC</td>
                  <td className="px-4 py-2 font-mono text-center text-white">{t.purchased_count}/{t.total_categories}</td>
                  <td className="px-4 py-2 text-slate-300">{t.completion_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Log */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center gap-2 text-sm font-bold text-white">
          <ShieldCheck className="w-4 h-4 text-violet-400" />
          Administrative Audit Trail
        </div>
        <div className="overflow-x-auto max-h-64">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#060B18] text-slate-400 font-mono uppercase sticky top-0">
              <tr>
                <th className="px-4 py-2.5">Time</th>
                <th className="px-4 py-2.5">Actor</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="px-4 py-2 font-mono text-slate-500 whitespace-nowrap">
                    {new Date(l.timestamp).toLocaleString()}
                  </td>
                  <td className="px-4 py-2 font-mono text-violet-300">{l.admin_username}</td>
                  <td className="px-4 py-2 font-mono text-cyan-300 font-semibold">{l.action}</td>
                  <td className="px-4 py-2 font-mono text-[11px] text-slate-400 truncate max-w-md">
                    {JSON.stringify(l.details)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Danger Zone: Reset Event Data */}
      <form onSubmit={handleReset} className="panel p-5 border-rose-500/40 bg-rose-500/5">
        <div className="flex items-center gap-2 text-sm font-bold text-rose-300 mb-1">
          <AlertTriangle className="w-4 h-4" />
          Reset Event Data (Explicit Confirmation Required)
        </div>
        <p className="text-xs text-rose-200/80 mb-3">
          Clears all auctions, bids, purchases, notifications, and resets groups to Stack 01. Type{" "}
          <code className="font-mono font-bold bg-rose-950/60 px-1.5 py-0.5 rounded">RESET STACK MARKET</code> to confirm.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <input
            type="text"
            value={resetPhrase}
            onChange={(e) => setResetPhrase(e.target.value)}
            placeholder="RESET STACK MARKET"
            className="px-3 py-2 rounded-lg bg-[#060B18] border border-rose-500/40 font-mono text-xs text-white w-56"
          />
          <label className="text-xs text-slate-300 flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={keepTeams} onChange={(e) => setKeepTeams(e.target.checked)} />
            Keep team accounts (reset balances to 500 SC)
          </label>
          <button
            type="submit"
            disabled={resetPhrase !== "RESET STACK MARKET"}
            className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-40"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset Event
          </button>
        </div>
      </form>
    </div>
  );
}
