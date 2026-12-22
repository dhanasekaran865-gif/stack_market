"use client";

import { useEffect, useRef, useState } from "react";
import { getStoredToken, WS_URL } from "./api";

export type WsEventHandler = (event: string, data: any) => void;

export function useMarketWebSocket(
  mode: "live" | "public" | "demo",
  onEvent: WsEventHandler,
  onReconnect?: () => void
) {
  const [connected, setConnected] = useState(false);
  const onEventRef = useRef(onEvent);
  const onReconnectRef = useRef(onReconnect);
  onEventRef.current = onEvent;
  onReconnectRef.current = onReconnect;

  useEffect(() => {
    let active = true;
    let ws: WebSocket | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let attempt = 0;
    let hadConnectedOnce = false;

    const connect = () => {
      if (!active) return;
      let url = `${WS_URL}/ws/${mode}`;
      if (mode === "live") {
        const token = getStoredToken();
        if (!token) {
          setConnected(false);
          return;
        }
        url += `?token=${encodeURIComponent(token)}`;
      }
      ws = new WebSocket(url);

      ws.onopen = () => {
        if (!active) return;
        setConnected(true);
        attempt = 0;
        if (hadConnectedOnce && onReconnectRef.current) {
          onReconnectRef.current();
        }
        hadConnectedOnce = true;
        pingTimer = setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 25000);
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg && msg.event && msg.event !== "pong") {
            onEventRef.current(msg.event, msg.data);
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (pingTimer) clearInterval(pingTimer);
        if (!active) return;
        setConnected(false);
        const delay = Math.min(10000, 800 * Math.pow(1.6, attempt));
        attempt += 1;
        retryTimer = setTimeout(connect, delay);
      };

      ws.onerror = () => {
        if (ws && ws.readyState === WebSocket.OPEN) ws.close();
      };
    };

    connect();

    return () => {
      active = false;
      if (retryTimer) clearTimeout(retryTimer);
      if (pingTimer) clearInterval(pingTimer);
      if (ws) ws.close();
    };
  }, [mode]);

  return connected;
}
