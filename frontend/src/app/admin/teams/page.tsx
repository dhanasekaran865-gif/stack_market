"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, Plus, Power, Users, Wand2 } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";
import type { GroupSnapshot } from "@/lib/types";

interface TeamRow {
  id: number;
  team_code: string;
  team_name: string;
  group_id: number;
  group_code: string;
  group_name: string;
  wallet_balance: number;
  starting_budget: number;
  total_spent: number;
  purchased_count: number;
  is_active: boolean;
}

interface GeneratedCredential {
  team_code: string;
  team_name: string;
  group_name: string;
  password: string;
  starting_budget: number;
}

export default function AdminTeamsPage() {
  const [teams, setTeams] = useState<TeamRow[]>([]);
  const [groups, setGroups] = useState<GroupSnapshot[]>([]);
  const [filterGroup, setFilterGroup] = useState<string>("");
  const [form, setForm] = useState({ team_code: "", team_name: "", group_id: "", password: "", starting_budget: "500" });
  const [generated, setGenerated] = useState<GeneratedCredential[]>([]);
  const [busy, setBusy] = useState(false);
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const [gList, tList] = await Promise.all([
        apiFetch<GroupSnapshot[]>("/api/admin/groups"),
        apiFetch<TeamRow[]>(`/api/admin/teams${filterGroup ? `?group_id=${filterGroup}` : ""}`),
      ]);
      setGroups(gList);
      setTeams(tList);
      setForm((f) => (!f.group_id && gList.length > 0 ? { ...f, group_id: String(gList[0].id) } : f));
    } catch {
      // ignore
    }
  }, [filterGroup]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiFetch("/api/admin/teams", {
        method: "POST",
        body: JSON.stringify({
          team_code: form.team_code.trim().toUpperCase(),
          team_name: form.team_name.trim(),
          group_id: Number(form.group_id),
          password: form.password,
          starting_budget: Number(form.starting_budget),
        }),
      });
      setForm((f) => ({ ...f, team_code: "", team_name: "", password: "" }));
      pushToast("Team Registered", "Team account created with starting Stack Coins.", "success");
      load();
    } catch (err) {
      pushToast("Error", err instanceof ApiError ? err.message : "Failed to register team", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleBulkGenerate = async () => {
    setBusy(true);
    try {
      const res = await apiFetch<{ created_count: number; credentials: GeneratedCredential[] }>(
        "/api/admin/teams/bulk-generate",
        { method: "POST", body: JSON.stringify({ count_per_group: 10, starting_budget: 500, prefix: "SM" }) }
      );
      setGenerated(res.credentials);
      pushToast("Bulk Generation Complete", `Created ${res.created_count} teams (target: 10 per group).`, "success");
      load();
    } catch (err) {
      pushToast("Error", err instanceof ApiError ? err.message : "Bulk generation failed", "error");
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (t: TeamRow) => {
    try {
      await apiFetch(`/api/admin/teams/${t.id}`, {
        method: "PUT",
        body: JSON.stringify({ is_active: !t.is_active }),
      });
      pushToast("Team Updated", `${t.team_code} is now ${!t.is_active ? "active" : "disabled"}.`, "info");
      load();
    } catch (err) {
      pushToast("Error", err instanceof ApiError ? err.message : "Failed", "error");
    }
  };

  const exportCredentialsCsv = () => {
    const header = "Team ID,Team Name,Group,Password,Starting Budget (SC)\n";
    const body = generated
      .map((c) => `${c.team_code},"${c.team_name}",${c.group_name},${c.password},${c.starting_budget}`)
      .join("\n");
    const blob = new Blob([header + body], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "stack_market_team_credentials.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
            <Users className="w-6 h-6 text-cyan-400" />
            Team Management ({teams.length} registered)
          </h1>
          <p className="text-sm text-slate-400 mt-0.5">Register teams, assign groups (10 per group), adjust budgets, or disable accounts.</p>
        </div>
        <button
          onClick={handleBulkGenerate}
          disabled={busy}
          className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold inline-flex items-center gap-2 disabled:opacity-50"
        >
          <Wand2 className="w-4 h-4" /> Auto-Fill 40 Teams (10/Group)
        </button>
      </div>

      {/* Generated Credentials Banner */}
      {generated.length > 0 && (
        <div className="panel p-5 border-violet-500/40 bg-violet-500/10">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
            <div>
              <h2 className="text-sm font-bold text-violet-200">Newly Generated Team Credentials ({generated.length})</h2>
              <p className="text-xs text-violet-300/80">Download now — passwords are stored securely hashed and cannot be retrieved later.</p>
            </div>
            <button
              onClick={exportCredentialsCsv}
              className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" /> Export Credentials CSV
            </button>
          </div>
          <div className="max-h-48 overflow-y-auto rounded-lg bg-[#060B18] border border-slate-800 p-3 font-mono text-xs grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
            {generated.map((c) => (
              <div key={c.team_code} className="p-2 rounded bg-slate-900/80 border border-slate-800">
                <div className="text-cyan-400 font-bold">{c.team_code}</div>
                <div className="text-slate-300 truncate">{c.team_name}</div>
                <div className="text-emerald-300">PW: {c.password}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Manual Register Form */}
      <form onSubmit={handleCreate} className="panel p-5 grid sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
        <div>
          <label className="block text-[11px] uppercase text-slate-400 font-semibold mb-1">Team ID</label>
          <input
            required
            value={form.team_code}
            onChange={(e) => setForm({ ...form, team_code: e.target.value })}
            placeholder="SM-A11"
            className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white font-mono"
          />
        </div>
        <div>
          <label className="block text-[11px] uppercase text-slate-400 font-semibold mb-1">Team Name</label>
          <input
            required
            value={form.team_name}
            onChange={(e) => setForm({ ...form, team_name: e.target.value })}
            placeholder="Nova Builders"
            className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white"
          />
        </div>
        <div>
          <label className="block text-[11px] uppercase text-slate-400 font-semibold mb-1">Group</label>
          <select
            value={form.group_id}
            onChange={(e) => setForm({ ...form, group_id: e.target.value })}
            className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white"
          >
            {groups.map((g) => (
              <option key={g.id} value={g.id}>{g.group_name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[11px] uppercase text-slate-400 font-semibold mb-1">Password</label>
          <input
            required
            type="text"
            minLength={4}
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            placeholder="Min 4 chars"
            className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white font-mono"
          />
        </div>
        <div>
          <label className="block text-[11px] uppercase text-slate-400 font-semibold mb-1">Budget (SC)</label>
          <input
            required
            type="number"
            min={0}
            value={form.starting_budget}
            onChange={(e) => setForm({ ...form, starting_budget: e.target.value })}
            className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white font-mono"
          />
        </div>
        <button
          type="submit"
          disabled={busy}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold inline-flex items-center justify-center gap-1.5"
        >
          <Plus className="w-4 h-4" /> Register
        </button>
      </form>

      {/* Filter & Table */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-800 flex items-center justify-between">
          <span className="text-sm font-semibold text-white">Registered Teams</span>
          <select
            value={filterGroup}
            onChange={(e) => setFilterGroup(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-[#060B18] border border-slate-700 text-xs text-white"
          >
            <option value="">All Groups</option>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>{g.group_name}</option>
            ))}
          </select>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#060B18] text-slate-400 font-mono uppercase">
              <tr>
                <th className="px-4 py-3">Team ID</th>
                <th className="px-4 py-3">Team Name</th>
                <th className="px-4 py-3">Group</th>
                <th className="px-4 py-3 text-right">Balance</th>
                <th className="px-4 py-3 text-right">Spent</th>
                <th className="px-4 py-3 text-center">Stacks</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {teams.map((t) => (
                <tr key={t.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 font-mono font-bold text-cyan-400">{t.team_code}</td>
                  <td className="px-4 py-2.5 font-medium text-white">{t.team_name}</td>
                  <td className="px-4 py-2.5 text-slate-300">{t.group_name}</td>
                  <td className="px-4 py-2.5 font-mono font-bold text-emerald-300 text-right">{t.wallet_balance} SC</td>
                  <td className="px-4 py-2.5 font-mono text-slate-400 text-right">{t.total_spent} SC</td>
                  <td className="px-4 py-2.5 font-mono text-center text-white">{t.purchased_count}/8</td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${t.is_active ? "bg-emerald-500/15 text-emerald-300" : "bg-rose-500/15 text-rose-300"}`}>
                      {t.is_active ? "ACTIVE" : "DISABLED"}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      onClick={() => toggleActive(t)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px]"
                    >
                      <Power className="w-3 h-3" /> {t.is_active ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
              {teams.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    No teams registered yet. Click &ldquo;Auto-Fill 40 Teams (10/Group)&rdquo; or add teams above.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
