import React from "react";

const STATUS_MAP: Record<string, { label: string; cls: string; dot?: string }> = {
  live: {
    label: "LIVE",
    cls: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
    dot: "bg-emerald-400 animate-pulse",
  },
  paused: {
    label: "PAUSED",
    cls: "bg-amber-500/15 text-amber-300 border-amber-500/35",
    dot: "bg-amber-400",
  },
  idle: {
    label: "READY",
    cls: "bg-slate-800/80 text-slate-300 border-slate-700",
    dot: "bg-slate-400",
  },
  awaiting_allocation: {
    label: "CAT COMPLETE",
    cls: "bg-cyan-500/15 text-cyan-300 border-cyan-500/35",
    dot: "bg-cyan-400",
  },
  completed: {
    label: "COMPLETED",
    cls: "bg-violet-500/15 text-violet-300 border-violet-500/35",
    dot: "bg-violet-400",
  },
  closed: {
    label: "CLOSED",
    cls: "bg-slate-800 text-slate-400 border-slate-700",
  },
  won: {
    label: "WON",
    cls: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
  },
  active_highest: {
    label: "HIGHEST",
    cls: "bg-cyan-500/15 text-cyan-300 border-cyan-500/35",
  },
  outbid: {
    label: "OUTBID",
    cls: "bg-amber-500/15 text-amber-300 border-amber-500/35",
  },
  lost: {
    label: "LOST",
    cls: "bg-slate-800 text-slate-400 border-slate-700",
  },
  cancelled: {
    label: "CANCELLED",
    cls: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  },
};

export function StatusBadge({ status }: { status: string }) {
  const cfg = STATUS_MAP[status] || {
    label: status.toUpperCase(),
    cls: "bg-slate-800 text-slate-300 border-slate-700",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold tracking-wider border ${cfg.cls}`}
    >
      {cfg.dot && <span className={`w-1.5 h-1.5 rounded-full ${cfg.dot}`} />}
      {cfg.label}
    </span>
  );
}
