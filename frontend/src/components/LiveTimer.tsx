"use client";

import React, { useEffect, useState } from "react";
import { Clock, Pause } from "lucide-react";

interface LiveTimerProps {
  endsAt: string | null;
  serverNow: string | null;
  status: string;
  secondsRemainingFallback?: number;
  size?: "sm" | "md" | "lg" | "xl";
}

export function LiveTimer({
  endsAt,
  serverNow,
  status,
  secondsRemainingFallback = 0,
  size = "md",
}: LiveTimerProps) {
  const [remaining, setRemaining] = useState<number>(secondsRemainingFallback);

  useEffect(() => {
    if (status === "paused") {
      setRemaining(secondsRemainingFallback);
      return;
    }
    if (status !== "live" || !endsAt) {
      setRemaining(0);
      return;
    }

    // Calculate clock drift offset relative to authoritative server time
    const serverMs = serverNow ? Date.parse(serverNow) : Date.now();
    const clientOffset = serverMs - Date.now();
    const endMs = Date.parse(endsAt);

    const tick = () => {
      const approxServerNow = Date.now() + clientOffset;
      const secs = Math.max(0, (endMs - approxServerNow) / 1000);
      setRemaining(secs);
    };

    tick();
    const timer = setInterval(tick, 100);
    return () => clearInterval(timer);
  }, [endsAt, serverNow, status, secondsRemainingFallback]);

  const mins = Math.floor(remaining / 60);
  const secs = Math.floor(remaining % 60);
  const formatted = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;

  const urgent = status === "live" && remaining <= 10;
  const warning = status === "live" && remaining > 10 && remaining <= 20;

  const sizeClasses = {
    sm: "text-sm px-2.5 py-1 gap-1.5",
    md: "text-lg px-3 py-1.5 gap-2",
    lg: "text-3xl px-5 py-2.5 gap-3",
    xl: "text-5xl px-6 py-3 gap-3.5",
  }[size];

  const colorClasses =
    status === "paused"
      ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
      : status !== "live"
      ? "bg-slate-800/70 text-slate-400 border-slate-700"
      : urgent
      ? "bg-rose-500/15 text-rose-300 border-rose-500/50 animate-pulse"
      : warning
      ? "bg-amber-500/10 text-amber-300 border-amber-500/40"
      : "bg-cyan-500/10 text-cyan-300 border-cyan-500/30";

  return (
    <div
      className={`inline-flex items-center font-mono font-bold tabular-nums rounded-lg border ${sizeClasses} ${colorClasses}`}
    >
      {status === "paused" ? (
        <Pause className={size === "sm" ? "w-3.5 h-3.5" : "w-5 h-5"} />
      ) : (
        <Clock className={size === "sm" ? "w-3.5 h-3.5" : size === "xl" ? "w-8 h-8" : "w-5 h-5"} />
      )}
      <span>{status === "paused" ? `${formatted}` : formatted}</span>
      {status === "paused" && size !== "sm" && (
        <span className="text-xs font-sans font-semibold uppercase tracking-wider ml-1">Paused</span>
      )}
    </div>
  );
}
