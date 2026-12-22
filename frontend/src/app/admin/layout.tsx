"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  Boxes,
  Gavel,
  LayoutDashboard,
  LogOut,
  Monitor,
  Network,
  Radio,
  Shield,
  Users,
} from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { useAuth } from "@/lib/auth";
import { useMarketWebSocket } from "@/lib/ws";

const ADMIN_NAV = [
  { href: "/admin", label: "Master Dashboard", icon: LayoutDashboard, superOnly: false },
  { href: "/admin/control", label: "Auction Control", icon: Gavel, superOnly: false },
  { href: "/admin/groups", label: "Group Management", icon: Network, superOnly: true },
  { href: "/admin/teams", label: "Team Management", icon: Users, superOnly: true },
  { href: "/admin/products", label: "Products & Slots", icon: Boxes, superOnly: true },
  { href: "/admin/reports", label: "Reports & Audit", icon: BarChart3, superOnly: true },
];

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const { role, user, loading, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!loading && role !== "super_admin" && role !== "moderator") {
      router.replace("/login");
    }
  }, [loading, role, router]);

  const wsConnected = useMarketWebSocket("live", () => {});

  if (loading || (role !== "super_admin" && role !== "moderator") || !user) {
    return (
      <div className="min-h-screen bg-[#04070f] flex items-center justify-center text-slate-400 text-sm">
        Verifying administrator access...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#04070f] text-slate-100 flex">
      {/* Sidebar */}
      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-slate-800/80 bg-[#050a16]">
        <div className="h-16 px-5 border-b border-slate-800/80 flex items-center justify-between">
          <Link href="/admin">
            <BrandLogo />
          </Link>
        </div>
        <div className="px-4 py-3 border-b border-slate-800/60 flex items-center justify-between text-xs">
          <span className="inline-flex items-center gap-1.5 text-violet-300 font-semibold">
            <Shield className="w-3.5 h-3.5" />{" "}
            {user.role === "super_admin"
              ? "Super Admin"
              : user.assigned_group_name
              ? `${user.assigned_group_name} Mod`
              : "Moderator"}
          </span>
          <span className={`inline-flex items-center gap-1 font-mono text-[10px] ${wsConnected ? "text-emerald-400" : "text-amber-400"}`}>
            <Radio className="w-3 h-3" /> {wsConnected ? "LIVE" : "SYNC"}
          </span>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {ADMIN_NAV.filter((item) => !item.superOnly || role === "super_admin").map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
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
          <div className="pt-4 mt-4 border-t border-slate-800/70">
            <Link
              href="/display"
              target="_blank"
              className="flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium text-slate-400 hover:text-cyan-300 hover:bg-slate-800/50"
            >
              <Monitor className="w-4 h-4" />
              Open Public Display ↗
            </Link>
          </div>
        </nav>
        <div className="p-3 border-t border-slate-800/80 flex items-center justify-between">
          <div className="text-xs truncate">
            <div className="font-semibold text-white">{user.username}</div>
            <div className="text-slate-500 truncate">{user.email}</div>
          </div>
          <button
            onClick={logout}
            className="p-2 rounded-lg text-slate-400 hover:text-rose-300 hover:bg-rose-500/10"
            title="Logout"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Mobile header */}
        <header className="lg:hidden sticky top-0 z-40 border-b border-slate-800 bg-[#050a16] px-4 py-2.5 flex items-center justify-between">
          <BrandLogo compact />
          <div className="flex items-center gap-2 overflow-x-auto text-xs">
            {ADMIN_NAV.filter((item) => !item.superOnly || role === "super_admin").map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className={`px-2 py-1 rounded whitespace-nowrap ${
                  pathname === item.href ? "bg-blue-600/20 text-cyan-300" : "text-slate-400"
                }`}
              >
                {item.label.split(" ")[0]}
              </Link>
            ))}
          </div>
          <button onClick={logout} className="text-slate-400 hover:text-rose-300">
            <LogOut className="w-4 h-4" />
          </button>
        </header>

        <main className="flex-1 p-4 sm:p-6 market-grid overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
