"use client";

import React, { createContext, useCallback, useContext, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";

type ToastSeverity = "info" | "success" | "warning" | "error";

interface ToastItem {
  id: string;
  title: string;
  message?: string;
  severity: ToastSeverity;
}

interface ToastContextValue {
  pushToast: (title: string, message?: string, severity?: ToastSeverity) => void;
}

const ToastContext = createContext<ToastContextValue>({ pushToast: () => {} });

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const remove = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (title: string, message?: string, severity: ToastSeverity = "info") => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [{ id, title, message, severity }, ...prev].slice(0, 5));
      setTimeout(() => remove(id), 4500);
    },
    [remove]
  );

  const iconFor = (sev: ToastSeverity) => {
    if (sev === "success") return <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />;
    if (sev === "warning") return <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />;
    if (sev === "error") return <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />;
    return <Info className="w-4 h-4 text-cyan-400 shrink-0 mt-0.5" />;
  };

  const borderFor = (sev: ToastSeverity) => {
    if (sev === "success") return "border-emerald-500/40 bg-[#071819]/95";
    if (sev === "warning") return "border-amber-500/40 bg-[#191307]/95";
    if (sev === "error") return "border-rose-500/40 bg-[#1a0910]/95";
    return "border-cyan-500/35 bg-[#0a1326]/95";
  };

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2 w-[340px] max-w-[calc(100vw-2rem)] pointer-events-none">
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, y: 16, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.96 }}
              transition={{ duration: 0.18 }}
              className={`pointer-events-auto border rounded-lg p-3 shadow-2xl backdrop-blur-md flex items-start gap-2.5 ${borderFor(t.severity)}`}
            >
              {iconFor(t.severity)}
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-slate-100 leading-tight">{t.title}</p>
                {t.message && <p className="text-xs text-slate-300 mt-1 leading-snug">{t.message}</p>}
              </div>
              <button
                onClick={() => remove(t.id)}
                className="text-slate-500 hover:text-slate-200 transition-colors"
                aria-label="Dismiss"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
