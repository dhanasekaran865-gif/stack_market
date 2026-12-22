"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Network, Plus } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";
import { StatusBadge } from "@/components/StatusBadge";
import type { GroupSnapshot } from "@/lib/types";

export default function AdminGroupsPage() {
  const [groups, setGroups] = useState<GroupSnapshot[]>([]);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      setGroups(await apiFetch<GroupSnapshot[]>("/api/admin/groups"));
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch("/api/admin/groups", {
        method: "POST",
        body: JSON.stringify({ group_code: code.trim(), group_name: name.trim() }),
      });
      setCode("");
      setName("");
      pushToast("Group Created", "New auction room initialized.", "success");
      load();
    } catch (err) {
      pushToast("Error", err instanceof ApiError ? err.message : "Failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
          <Network className="w-6 h-6 text-cyan-400" />
          Group Management
        </h1>
        <p className="text-sm text-slate-400 mt-1">Manage independent simultaneous auction rooms (default: Groups A, B, C, D).</p>
      </div>

      <form onSubmit={handleCreate} className="panel p-4 flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-[11px] text-slate-400 uppercase font-semibold mb-1">Group Code</label>
          <input
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="e.g. E"
            className="px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white font-mono w-28"
          />
        </div>
        <div className="flex-1 min-w-[180px]">
          <label className="block text-[11px] text-slate-400 uppercase font-semibold mb-1">Group Name</label>
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Group E"
            className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-sm text-white"
          />
        </div>
        <button
          type="submit"
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold inline-flex items-center gap-1.5"
        >
          <Plus className="w-4 h-4" /> Add Group
        </button>
      </form>

      <div className="grid md:grid-cols-2 gap-4">
        {groups.map((g) => (
          <div key={g.id} className="panel p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <span className="w-10 h-10 rounded-lg bg-blue-600/20 border border-blue-500/30 font-mono font-bold text-blue-300 flex items-center justify-center">
                  {g.group_code}
                </span>
                <div>
                  <h2 className="font-bold text-white">{g.group_name}</h2>
                  <p className="text-xs font-mono text-slate-400">
                    {g.current_category ? `${g.current_category.code}: ${g.current_category.name}` : "Standby"}
                  </p>
                </div>
              </div>
              <StatusBadge status={g.status} />
            </div>
            <div className="grid grid-cols-3 gap-3 mt-4 text-xs font-mono">
              <div className="p-2.5 rounded bg-[#060B18] border border-slate-800">
                <span className="text-slate-500 block">Teams</span>
                <span className="text-white font-bold">{g.total_teams}</span>
              </div>
              <div className="p-2.5 rounded bg-[#060B18] border border-slate-800">
                <span className="text-slate-500 block">Done Cats</span>
                <span className="text-cyan-300 font-bold">{g.completed_categories_count}/{g.total_categories}</span>
              </div>
              <div className="p-2.5 rounded bg-[#060B18] border border-slate-800">
                <span className="text-slate-500 block">Spent</span>
                <span className="text-emerald-400 font-bold">{g.total_spent} SC</span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
