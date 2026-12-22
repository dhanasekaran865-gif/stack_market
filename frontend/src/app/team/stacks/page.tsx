"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Clock, Download, Layers } from "lucide-react";
import { apiFetch, downloadFile } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";
import type { TeamDashboardData } from "@/lib/types";

export default function TeamStacksPage() {
  const [data, setData] = useState<TeamDashboardData | null>(null);
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      setData(await apiFetch<TeamDashboardData>("/api/team/dashboard"));
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleDownloadPdf = async () => {
    if (!data) return;
    try {
      await downloadFile("/api/team/stack-report/pdf", `${data.team.team_code}_stack_certificate.pdf`);
      pushToast("Certificate Downloaded", "Your permitted technology stack PDF is ready.", "success");
    } catch {
      pushToast("Download Error", "Failed to download stack certificate.", "error");
    }
  };

  if (!data) return <div className="text-slate-400 text-sm py-12 text-center">Loading purchased stacks...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
            <Layers className="w-6 h-6 text-cyan-400" />
            My Purchased Stacks
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Official technology inventory won by {data.team.team_name} ({data.team.purchased_count}/{data.team.total_categories} complete).
          </p>
        </div>
        <button
          onClick={handleDownloadPdf}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-semibold inline-flex items-center gap-2 self-start"
        >
          <Download className="w-4 h-4" />
          Download Stack Certificate (PDF)
        </button>
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {data.stack_slots.map((s) => (
          <div
            key={s.category_id}
            className={`panel p-5 flex flex-col justify-between ${
              s.purchase ? "border-emerald-500/40 bg-emerald-500/5" : ""
            }`}
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-cyan-400">{s.code}</span>
                {s.purchase ? (
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-400">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Owned
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                    <Clock className="w-3.5 h-3.5" /> {s.status === "current" ? "Active" : "Pending"}
                  </span>
                )}
              </div>
              <h2 className="text-base font-bold text-white mt-2">{s.name}</h2>

              {s.purchase ? (
                <div className="mt-4 p-3 rounded-lg bg-[#060B18] border border-emerald-500/30">
                  <div className="text-sm font-bold text-emerald-300">{s.purchase.product_name}</div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-snug">
                    {s.purchase.product_description}
                  </p>
                </div>
              ) : (
                <div className="mt-4 p-4 rounded-lg border border-dashed border-slate-800 text-center text-xs text-slate-500">
                  Not acquired yet
                </div>
              )}
            </div>

            <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs font-mono">
              <span className="text-slate-500">Price Paid</span>
              <span className={s.purchase ? "text-emerald-300 font-bold" : "text-slate-500"}>
                {s.purchase ? `${s.purchase.winning_amount} SC` : `Base ${s.base_price} SC`}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
