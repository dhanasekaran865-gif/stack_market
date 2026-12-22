"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Gavel, History, Layers, LayoutDashboard, LogOut, Radio, Wallet } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { useAuth } from "@/lib/auth";
import { useMarketWebSocket } from "@/lib/ws";

const NAV_ITEMS = [
  { href: "/team", label: "Dashboard", icon: LayoutDashboard },
  { href: "/team/auction", label: "Live Auction", icon: Gavel },
  { href: "/team/stacks", label: "My Stacks", icon: Layers },
  { href: "/team/history", label: "History", icon: History },
];

export default function TeamLayout({ children }: { children: React.ReactNode }) {
  const { role, user, loading, logout, refreshUser } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && role !== "team") {
      router.replace("/login");
    }
  }, [loading, role, router]);

  const wsConnected = useMarketWebSocket(
    "live",
    (event) => {
      if (event === "auction_closed" || event === "group_updated") {
        refreshUser();
      }
    },
    refreshUser
  );

  if (loading || role !== "team" || !user) {
    return (
      <div className="min-h-screen bg-[#04070f] flex items-center justify-center text-slate-400 text-sm">
        Loading team session...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#04070f] market-grid text-slate-100 flex flex-col">
      {/* Top Navigation */}
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#050a16]/95 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-6">
            <Link href="/team">
              <BrandLogo />
            </Link>
            <nav className="hidden md:flex items-center gap-1">
              {NAV_ITEMS.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`px-3 py-1.5 rounded-lg text-sm font-medium inline-flex items-center gap-1.5 transition-colors ${
                      active
                        ? "bg-blue-600/20 text-cyan-300 border border-blue-500/30"
                        : "text-slate-400 hover:text-white hover:bg-slate-800/60"
                    }`}
                  >
                    <item.icon className="w-4 h-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`hidden sm:inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 rounded-full border ${
                wsConnected
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-300"
              }`}
            >
              <Radio className="w-3 h-3" />
              {wsConnected ? "LIVE" : "SYNC"}
            </span>
            <div className="hidden sm:flex items-center gap-2 px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-xs">
              <span className="font-mono font-bold text-cyan-400">{user.team_code}</span>
              <span className="text-slate-600">|</span>
              <span className="text-slate-300 font-medium">{user.group_name}</span>
            </div>
            <div className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-emerald-500/10 border border-emerald-500/30 font-mono text-sm font-bold text-emerald-300 tabular-nums">
              <Wallet className="w-4 h-4" />
              {user.wallet_balance ?? 0} SC
            </div>
            <button
              onClick={logout}
              className="p-2 rounded-lg text-slate-400 hover:text-rose-300 hover:bg-rose-500/10 transition-colors"
              title="Logout"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
        {/* Mobile Nav */}
        <div className="flex md:hidden border-t border-slate-800/80 px-2 py-1.5 justify-around">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`px-2.5 py-1 rounded-md text-xs font-medium inline-flex items-center gap-1 ${
                  active ? "bg-blue-600/20 text-cyan-300" : "text-slate-400"
                }`}
              >
                <item.icon className="w-3.5 h-3.5" />
                {item.label}
              </Link>
            );
          })}
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">{children}</main>
    </div>
  );
}
