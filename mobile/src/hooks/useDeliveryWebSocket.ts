import { useEffect, useRef, useState } from 'react';
import { API_BASE_URL, ensureFreshAccessToken } from '../api/client';
import { useAuthStore } from '../store/authStore';

export interface WsEnvelope {
  event: string;
  room: string;
  timestamp: string;
  data?: Record<string, unknown>;
}

function buildWsUrl(room: string, token: string): string {
  const wsBase = API_BASE_URL.replace(/^https:\/\//i, 'wss://').replace(
    /^http:\/\//i,
    'ws://'
  );
  return `${wsBase}/ws?room=${encodeURIComponent(room)}&token=${encodeURIComponent(token)}`;
}

export function useDeliveryWebSocket(
  room: string | null | undefined,
  onEvent?: (envelope: WsEnvelope) => void
) {
  const accessToken = useAuthStore((s) => s.accessToken);
  const [connected, setConnected] = useState(false);
  const [wsError, setWsError] = useState<string | null>(null);
  const [lastEvent, setLastEvent] = useState<WsEnvelope | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const handlerRef = useRef(onEvent);

  useEffect(() => {
    handlerRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    if (!room || !accessToken) {
      return;
    }

    let cancelled = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let attempt = 0;

    const connect = async (forceTokenRefresh = false) => {
      if (cancelled) return;
      const activeTok = await ensureFreshAccessToken(forceTokenRefresh);
      if (!activeTok || cancelled) {
        return;
      }

      const url = buildWsUrl(room, activeTok);
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (cancelled) {
          ws.close();
          return;
        }
        attempt = 0;
        setConnected(true);
        setWsError(null);
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ action: 'PING' }));
          }
        }, 25000);
      };

      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data) as WsEnvelope;
          setLastEvent(parsed);
          // Skip noisy keep-alive / ack frames from triggering query invalidation loops
          if (!['CONNECTED', 'PONG', 'LOCATION_ACK', 'ERROR'].includes(parsed.event)) {
            handlerRef.current?.(parsed);
          }
        } catch {
          // Ignore malformed WS frame.
        }
      };

      ws.onclose = (closeEvt) => {
        if (pingTimer) clearInterval(pingTimer);
        if (cancelled) return;
        setConnected(false);

        if (closeEvt.code === 4003) {
          setWsError('Not authorized for live tracking room.');
          return;
        }
        const needRefresh = closeEvt.code === 4001;
        attempt += 1;
        const delayMs = Math.min(15000, 2000 * Math.pow(2, Math.min(attempt - 1, 3)));
        reconnectTimer = setTimeout(() => {
          void connect(needRefresh);
        }, delayMs);
      };

      ws.onerror = () => {
        if (!cancelled) {
          setConnected(false);
        }
      };
    };

    void connect(false);

    return () => {
      cancelled = true;
      setConnected(false);
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [room, accessToken]);

  const sendMessage = (payload: Record<string, unknown>): boolean => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(payload));
      return true;
    }
    return false;
  };

  return { connected, wsError, lastEvent, sendMessage };
}
