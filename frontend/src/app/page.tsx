"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Cpu,
  Database,
  Gavel,
  Globe,
  KeyRound,
  Layout,
  MessageSquare,
  Monitor,
  Play,
  Search,
  Server,
  ShieldCheck,
  Sparkles,
  Timer,
  Users,
  Wallet,
} from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { API_URL } from "@/lib/api";

interface CatalogCategory {
  id: number;
  code: string;
  name: string;
  description: string;
  sequence_number: number;
  base_price: number;
  products: { id: number; product_name: string; description: string; base_price: number }[];
}

const CAT_ICONS = [Sparkles, Cpu, MessageSquare, Search, Database, Layout, Server, KeyRound];

const RULES = [
  "40 teams compete across 4 independent auction rooms (Groups A, B, C, and D — 10 teams per group).",
  "Every team starts with 500 Stack Coins (SC) and must purchase exactly one technology from each of the 8 categories.",
  "Categories unlock strictly in sequence (Stack 01 through Stack 08) once every team in a group completes the current category.",
  "A team cannot bid beyond its wallet balance or hold active highest bids on two different products in the same category.",
  "Coins are deducted atomically only upon winning. Losing or outbid bids never deduct coins.",
  "Server-side countdown timers enforce fair play with anti-sniping protection (+10s if a valid bid lands in the final 10 seconds).",
];

export default function LandingPage() {
  const [categories, setCategories] = useState<CatalogCategory[]>([]);
  const [meta, setMeta] = useState({ starting_budget: 500, min_bid_increment: 10, auction_duration_seconds: 60 });

  useEffect(() => {
    fetch(`${API_URL}/api/public/catalog`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.categories) {
          setCategories(data.categories);
          setMeta({
            starting_budget: data.starting_budget,
            min_bid_increment: data.min_bid_increment,
            auction_duration_seconds: data.auction_duration_seconds,
          });
        }
      })
      .catch(() => {});
  }, []);

  return (
    <div className="min-h-screen bg-[#04070f] market-grid text-slate-100">
      {/* Top Bar */}
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#04070f]/85 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link href="/">
            <BrandLogo />
          </Link>
          <nav className="hidden md:flex items-center gap-6 text-sm text-slate-300">
            <a href="#how-it-works" className="hover:text-white transition-colors">How It Works</a>
            <a href="#categories" className="hover:text-white transition-colors">Categories</a>
            <a href="#rules" className="hover:text-white transition-colors">Rules</a>
            <Link href="/display" className="hover:text-cyan-400 transition-colors flex items-center gap-1.5">
              <Monitor className="w-3.5 h-3.5" />
              Live Display
            </Link>
            <Link href="/demo" className="hover:text-violet-400 transition-colors flex items-center gap-1.5">
              <Play className="w-3.5 h-3.5" />
              Demo Sandbox
            </Link>
          </nav>
          <div className="flex items-center gap-2.5">
            <Link
              href="/login"
              className="px-4 py-2 text-sm font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white transition-colors inline-flex items-center gap-1.5"
            >
              Login <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 pt-16 pb-20 md:pt-24 md:pb-24">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 text-cyan-300 text-xs font-semibold tracking-wider uppercase mb-6">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
            Live Technology Auction Exchange
          </div>
          <h1 className="text-4xl sm:text-6xl font-bold tracking-tight text-white leading-[1.05]">
            STACK <span className="text-cyan-400">MARKET</span>
          </h1>
          <p className="mt-4 text-lg sm:text-xl font-medium text-blue-300/90">
            Bid Smart. Build Better. Think Beyond.
          </p>
          <p className="mt-5 text-slate-300 text-base sm:text-lg leading-relaxed max-w-2xl">
            Forty engineering teams across four simultaneous auction rooms compete in real time using Stack Coins to acquire one winning technology from each of eight core stack categories.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              href="/login"
              className="px-6 py-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold text-sm transition-colors inline-flex items-center gap-2"
            >
              Enter Auction Portal <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/display"
              className="px-6 py-3 rounded-lg border border-slate-700 bg-slate-900/70 hover:border-cyan-500/50 text-slate-100 font-semibold text-sm transition-colors inline-flex items-center gap-2"
            >
              <Monitor className="w-4 h-4 text-cyan-400" />
              Public Event Display
            </Link>
            <Link
              href="/demo"
              className="px-6 py-3 rounded-lg border border-violet-500/40 bg-violet-500/10 hover:bg-violet-500/20 text-violet-200 font-semibold text-sm transition-colors inline-flex items-center gap-2"
            >
              <Play className="w-4 h-4" />
              Try Demo Sandbox
            </Link>
          </div>
        </div>

        {/* Key Metrics Strip */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mt-14">
          {[
            { label: "Competing Teams", value: "40", sub: "10 teams per group", icon: Users },
            { label: "Auction Rooms", value: "4", sub: "Groups A, B, C & D", icon: Globe },
            { label: "Starting Budget", value: `${meta.starting_budget} SC`, sub: "Virtual Stack Coins", icon: Wallet },
            { label: "Stack Categories", value: "8", sub: "Sequential live rounds", icon: Gavel },
          ].map((stat, idx) => (
            <motion.div
              key={stat.label}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.06 }}
              className="panel p-5"
            >
              <div className="flex items-center justify-between text-slate-400 text-xs font-medium uppercase tracking-wider">
                {stat.label}
                <stat.icon className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="mt-2 font-mono text-2xl sm:text-3xl font-bold text-white tabular-nums">
                {stat.value}
              </div>
              <div className="text-xs text-slate-400 mt-1">{stat.sub}</div>
            </motion.div>
          ))}
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="border-t border-slate-800/70 bg-[#060B18]/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-20">
          <div className="mb-10">
            <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">How the Exchange Works</h2>
            <p className="text-slate-400 mt-2">Four phases from preparation to final technology stack verification.</p>
          </div>
          <div className="grid md:grid-cols-4 gap-5">
            {[
              { step: "01", title: "Room Assignment", desc: "40 teams log in with issued credentials and enter their isolated group room (A–D) with 500 SC.", icon: ShieldCheck },
              { step: "02", title: "Live Bidding", desc: `Admin opens sequential categories. Place bids in +${meta.min_bid_increment} SC increments against an authoritative ${meta.auction_duration_seconds}s timer.`, icon: Timer },
              { step: "03", title: "Atomic Settlement", desc: "When the clock hits zero, winning bids deduct Stack Coins automatically and update team inventories live.", icon: Wallet },
              { step: "04", title: "Build & Verify", desc: "After Stack 08 closes, download your official stack certificate PDF and build using your won technologies.", icon: Cpu },
            ].map((item) => (
              <div key={item.step} className="panel p-5 flex flex-col">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-semibold text-cyan-400">PHASE {item.step}</span>
                  <item.icon className="w-4 h-4 text-blue-400" />
                </div>
                <h3 className="text-base font-semibold text-white mt-3">{item.title}</h3>
                <p className="text-sm text-slate-400 mt-2 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Eight Technology Categories */}
      <section id="categories" className="border-t border-slate-800/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-20">
          <div className="mb-10 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
            <div>
              <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">Eight Technology Categories</h2>
              <p className="text-slate-400 mt-2">Auctioned in identical sequential order across Groups A, B, C, and D.</p>
            </div>
            <span className="text-xs font-mono text-slate-400 uppercase tracking-wider">
              {categories.reduce((acc, c) => acc + c.products.length, 0) || 60} Catalog Products
            </span>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {categories.map((cat, idx) => {
              const Icon = CAT_ICONS[idx % CAT_ICONS.length];
              return (
                <div key={cat.id} className="panel p-5 hover:border-blue-500/40 transition-colors flex flex-col">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] font-semibold px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/25">
                      {cat.code}
                    </span>
                    <span className="font-mono text-xs font-semibold text-cyan-400">
                      Base {cat.base_price} SC
                    </span>
                  </div>
                  <div className="flex items-center gap-2.5 mt-3.5">
                    <Icon className="w-4 h-4 text-slate-300 shrink-0" />
                    <h3 className="text-base font-semibold text-white">{cat.name}</h3>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {cat.products.map((p) => (
                      <span
                        key={p.id}
                        className="text-[11px] px-2 py-0.5 rounded bg-slate-800/80 text-slate-300 border border-slate-700/70"
                      >
                        {p.product_name}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Rules */}
      <section id="rules" className="border-t border-slate-800/70 bg-[#060B18]/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-20">
          <h2 className="text-2xl sm:text-3xl font-bold text-white tracking-tight mb-8">Exchange Rules & Fairness</h2>
          <div className="grid md:grid-cols-2 gap-4">
            {RULES.map((rule, i) => (
              <div key={i} className="panel p-4 flex items-start gap-3.5">
                <span className="font-mono text-xs font-bold text-cyan-400 bg-cyan-500/10 border border-cyan-500/30 rounded w-7 h-7 flex items-center justify-center shrink-0">
                  {i + 1}
                </span>
                <p className="text-sm text-slate-300 leading-relaxed">{rule}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 py-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-500">
          <div className="flex items-center gap-3">
            <BrandLogo compact />
            <span>STACK MARKET — Bid Smart. Build Better. Think Beyond.</span>
          </div>
          <div className="flex items-center gap-5">
            <Link href="/login" className="hover:text-slate-300">Portal Login</Link>
            <Link href="/display" className="hover:text-slate-300">Public Display</Link>
            <Link href="/demo" className="hover:text-slate-300">Demo Sandbox</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
