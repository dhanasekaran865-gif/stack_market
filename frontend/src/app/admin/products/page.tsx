"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Boxes, CheckCircle2, Save } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api";
import { useToast } from "@/components/ui/ToastProvider";

interface ProductRow {
  id: number;
  category_id: number;
  product_name: string;
  description: string;
  base_price: number;
  available_slots: number;
  is_active: boolean;
}

interface CategoryWithProducts {
  id: number;
  code: string;
  name: string;
  sequence_number: number;
  base_price: number;
  total_active_slots_per_group: number;
  inventory_ok: boolean;
  products: ProductRow[];
}

export default function AdminProductsPage() {
  const [cats, setCats] = useState<CategoryWithProducts[]>([]);
  const [edits, setEdits] = useState<Record<number, { base_price: number; available_slots: number; is_active: boolean }>>({});
  const { pushToast } = useToast();

  const load = useCallback(async () => {
    try {
      const list = await apiFetch<CategoryWithProducts[]>("/api/admin/categories");
      setCats(list);
      const map: Record<number, { base_price: number; available_slots: number; is_active: boolean }> = {};
      for (const c of list) {
        for (const p of c.products) {
          map[p.id] = { base_price: p.base_price, available_slots: p.available_slots, is_active: p.is_active };
        }
      }
      setEdits(map);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const saveProduct = async (p: ProductRow) => {
    const e = edits[p.id];
    if (!e) return;
    try {
      await apiFetch(`/api/admin/products/${p.id}`, {
        method: "PUT",
        body: JSON.stringify(e),
      });
      pushToast("Saved", `${p.product_name} updated.`, "success");
      load();
    } catch (err) {
      pushToast("Error", err instanceof ApiError ? err.message : "Failed to save", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
          <Boxes className="w-6 h-6 text-cyan-400" />
          Products & Inventory Slots
        </h1>
        <p className="text-sm text-slate-400 mt-0.5">
          Configure base prices and winning slots per group. Each category requires at least 10 active slots per group.
        </p>
      </div>

      <div className="space-y-5">
        {cats.map((c) => (
          <div key={c.id} className="panel overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 bg-[#060B18]">
              <div className="flex items-center gap-3">
                <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                  {c.code}
                </span>
                <h2 className="text-base font-bold text-white">{c.name}</h2>
                <span className="text-xs font-mono text-slate-400">Default Base: {c.base_price} SC</span>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 text-xs font-mono font-semibold px-2.5 py-1 rounded-full border ${
                  c.inventory_ok
                    ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                    : "bg-rose-500/10 border-rose-500/30 text-rose-300"
                }`}
              >
                {c.inventory_ok ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertTriangle className="w-3.5 h-3.5" />}
                {c.total_active_slots_per_group} slots / group {c.inventory_ok ? "OK" : "(Need >= 10)"}
              </span>
            </div>

            <div className="divide-y divide-slate-800/70">
              {c.products.map((p) => {
                const e = edits[p.id] || { base_price: p.base_price, available_slots: p.available_slots, is_active: p.is_active };
                return (
                  <div key={p.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3 hover:bg-slate-800/20">
                    <div className="min-w-[200px] flex-1">
                      <div className="font-semibold text-sm text-white">{p.product_name}</div>
                      <div className="text-[11px] text-slate-400 truncate max-w-md">{p.description}</div>
                    </div>
                    <div className="flex items-center gap-3 text-xs">
                      <label className="flex items-center gap-1.5 text-slate-400">
                        Base
                        <input
                          type="number"
                          min={0}
                          value={e.base_price}
                          onChange={(ev) =>
                            setEdits((prev) => ({
                              ...prev,
                              [p.id]: { ...e, base_price: Number(ev.target.value) },
                            }))
                          }
                          className="w-20 px-2 py-1 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
                        />
                      </label>
                      <label className="flex items-center gap-1.5 text-slate-400">
                        Slots
                        <input
                          type="number"
                          min={1}
                          value={e.available_slots}
                          onChange={(ev) =>
                            setEdits((prev) => ({
                              ...prev,
                              [p.id]: { ...e, available_slots: Number(ev.target.value) },
                            }))
                          }
                          className="w-16 px-2 py-1 rounded bg-[#060B18] border border-slate-700 font-mono text-white"
                        />
                      </label>
                      <label className="flex items-center gap-1.5 text-slate-400 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={e.is_active}
                          onChange={(ev) =>
                            setEdits((prev) => ({
                              ...prev,
                              [p.id]: { ...e, is_active: ev.target.checked },
                            }))
                          }
                        />
                        Active
                      </label>
                      <button
                        onClick={() => saveProduct(p)}
                        className="px-2.5 py-1 rounded bg-blue-600/20 border border-blue-500/40 hover:bg-blue-600/30 text-blue-300 font-semibold inline-flex items-center gap-1"
                      >
                        <Save className="w-3 h-3" /> Save
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
