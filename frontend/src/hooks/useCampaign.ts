import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import type { CampaignSnapshot, RunEvent } from '../api/types';

/**
 * Fetches (and refetches) the full campaign snapshot for a run.
 */
export function useCampaignSnapshot(id: string) {
  const [data, setData] = useState<CampaignSnapshot | null>(null);
  const [fetching, setFetching] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const pending = useRef<AbortController>();

  const refetch = useCallback(async () => {
    if (!id) return;
    pending.current?.abort();
    const request = new AbortController();
    pending.current = request;
    setFetching(true);
    setError(null);
    try {
      const snapshot = await api.getCampaign(id, request.signal);
      if (!request.signal.aborted) setData(snapshot);
    } catch (err) {
      if (!request.signal.aborted) {
        setError(err instanceof Error ? err.message : 'Failed to load campaign');
      }
    } finally {
      if (!request.signal.aborted) setFetching(false);
    }
  }, [id]);

  useEffect(() => {
    void refetch();
    return () => pending.current?.abort();
  }, [refetch]);

  useEffect(() => {
    const onUpdated = (e: Event) => {
      const targetRunId = (e as CustomEvent<{ runId?: string }>).detail?.runId;
      if (!targetRunId || targetRunId === id) void refetch();
    };
    window.addEventListener('campaign-updated', onUpdated);
    return () => window.removeEventListener('campaign-updated', onUpdated);
  }, [id, refetch]);

  return { data, loading: !data && fetching, refreshing: !!data && fetching, error, refetch };
}

const RECONNECT_DELAY_MS = 3000;

/**
 * Subscribes to the server-sent event stream for a run.
 * Lets EventSource resume from the last event ID after a disconnect.
 */
export function useCampaignEvents(
  id: string,
  onEvent: (e: RunEvent) => void,
): { connected: boolean } {
  const [connected, setConnected] = useState(false);
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!id) return;
    let lastId = 0;
    let source: EventSource | null = null;
    let retryTimer: number | undefined;
    let closed = false;

    const connect = () => {
      if (closed) return;
      try {
        source = new EventSource(api.eventsUrl(id), { withCredentials: true });
      } catch {
        retryTimer = window.setTimeout(connect, RECONNECT_DELAY_MS);
        return;
      }

      source.onopen = () => {
        if (!closed) setConnected(true);
      };

      source.onmessage = (msg) => {
        try {
          const event = JSON.parse(msg.data) as RunEvent;
          const eventId = Number(msg.lastEventId || event.id);
          if (Number.isSafeInteger(eventId) && eventId > 0) {
            if (eventId <= lastId) return;
            lastId = eventId;
          }
          if (event.type === 'run_completed' || event.type === 'run_failed') {
            source?.close();
            setConnected(false);
          }
          onEventRef.current(event);
        } catch {
          /* ignore malformed frames */
        }
      };

      source.onerror = () => {
        setConnected(false);
      };
    };

    connect();

    return () => {
      closed = true;
      window.clearTimeout(retryTimer);
      source?.close();
      setConnected(false);
    };
  }, [id]);

  return { connected };
}
