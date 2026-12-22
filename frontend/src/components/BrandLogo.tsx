import React from "react";
import { Layers } from "lucide-react";

export function BrandLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 via-cyan-500 to-violet-600 flex items-center justify-center shadow-sm">
        <Layers className="w-4 h-4 text-white" strokeWidth={2.4} />
      </div>
      {!compact && (
        <div className="leading-none">
          <span className="font-bold tracking-tight text-white text-base">
            STACK <span className="text-cyan-400">MARKET</span>
          </span>
        </div>
      )}
    </div>
  );
}
