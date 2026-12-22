"use client";

import React, { useEffect, useState } from "react";
import { History, Receipt } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

interface HistoryPayload {
  bids: {
    id: number;
    auction_id: number;
    category_name: string;
    product_name: string;
    bid_amount: number;
    status: string;
    created_at: string;
  }[];
  transactions: {
    id: number;
    transaction_type: string;
    amount: number;
    balance_after: number;
    reference_id: string;
    description: string;
    created_at: string;
  }[];
}

export default function TeamHistoryPage() {
  const [data, setData] = useState<HistoryPayload | null>(null);

  useEffect(() => {
    apiFetch<HistoryPayload>("/api/team/history").then(setData).catch(() => {});
  }, []);

  if (!data) return <div className="text-slate-400 text-sm py-12 text-center">Loading history...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
          <History className="w-6 h-6 text-cyan-400" />
          Auction History & Wallet Ledger
        </h1>
        <p className="text-sm text-slate-400 mt-1">Immutable record of every bid placed and every Stack Coin transaction.</p>
      </div>

      {/* Transactions */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center gap-2">
          <Receipt className="w-4 h-4 text-emerald-400" />
          <h2 className="text-sm font-bold text-white">Wallet Transactions</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#060B18] text-slate-400 font-mono uppercase">
              <tr>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Description</th>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3 text-right">Balance After</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.transactions.map((tx) => (
                <tr key={tx.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-mono text-cyan-300 uppercase">{tx.transaction_type}</td>
                  <td className="px-4 py-3 text-slate-300">{tx.description}</td>
                  <td className="px-4 py-3 font-mono text-slate-500">{tx.reference_id || "-"}</td>
                  <td
                    className={`px-4 py-3 font-mono font-bold text-right ${
                      tx.amount >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {tx.amount >= 0 ? `+${tx.amount}` : tx.amount} SC
                  </td>
                  <td className="px-4 py-3 font-mono font-bold text-white text-right">{tx.balance_after} SC</td>
                </tr>
              ))}
              {data.transactions.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">No transactions yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bids */}
      <div className="panel overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h2 className="text-sm font-bold text-white">My Bidding History</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#060B18] text-slate-400 font-mono uppercase">
              <tr>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Product</th>
                <th className="px-4 py-3 text-right">Bid Amount</th>
                <th className="px-4 py-3">Outcome</th>
                <th className="px-4 py-3 text-right">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.bids.map((b) => (
                <tr key={b.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-3 text-slate-400">{b.category_name}</td>
                  <td className="px-4 py-3 font-semibold text-white">{b.product_name}</td>
                  <td className="px-4 py-3 font-mono font-bold text-cyan-300 text-right">{b.bid_amount} SC</td>
                  <td className="px-4 py-3">
                    <StatusBadge status={b.status} />
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-500 text-right">
                    {new Date(b.created_at).toLocaleTimeString()}
                  </td>
                </tr>
              ))}
              {data.bids.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">No bids placed yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
