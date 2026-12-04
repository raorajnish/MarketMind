import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import type { RunEvent } from '../api/types';
import { subscribeRuns, unwatchRun, type WatchedRun } from '../lib/runWatcher';
import { CheckIcon } from './ui/icons';
import { cx } from '../lib/cx';

const DISMISS_MS = 6000;

interface Toast {
  runId: string;
  label: string;
  status: 'completed' | 'failed';
  detail: string;
}

function AlertIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7.5v5.5" />
      <circle cx="12" cy="16.4" r="0.4" fill="currentColor" />
    </svg>
  );
}

/**
 * Global run-completion toasts. Mounted once in App; watches runs registered
 * via watchRun() (one SSE stream each) and toasts on run_completed/run_failed.
 * Never stacks duplicates for the same run.
 */
export default function RunToasts() {
  const navigate = useNavigate();
  const [toasts, setToasts] = useState<Toast[]>([]);
  const notifiedRef = useRef<Set<string>>(new Set());
  const timersRef = useRef<Map<string, number>>(new Map());

  const dismiss = (runId: string) => {
    const t = timersRef.current.get(runId);
    if (t) window.clearTimeout(t);
    timersRef.current.delete(runId);
    setToasts((ts) => ts.filter((x) => x.runId !== runId));
  };

  useEffect(() => {
    const sources = new Map<string, EventSource>();

    const pushToast = (t: Toast) => {
      if (notifiedRef.current.has(t.runId)) return;
      notifiedRef.current.add(t.runId);
      setToasts((ts) => [...ts.filter((x) => x.runId !== t.runId), t]);
      const timer = window.setTimeout(() => dismiss(t.runId), DISMISS_MS);
      timersRef.current.set(t.runId, timer);
    };

    const watch = (w: WatchedRun) => {
      if (sources.has(w.runId) || notifiedRef.current.has(w.runId)) return;
      let source: EventSource;
      try {
        source = new EventSource(api.eventsUrl(w.runId), { withCredentials: true });
      } catch {
        return;
      }
      sources.set(w.runId, source);
      source.onmessage = (msg) => {
        let event: RunEvent;
        try {
          event = JSON.parse(msg.data) as RunEvent;
        } catch {
          return;
        }
        if (event.type !== 'run_completed' && event.type !== 'run_failed') return;
        source.close();
        sources.delete(w.runId);
        unwatchRun(w.runId);
        const snap = (event.data as { snapshot?: { assets?: unknown[] } } | undefined)
          ?.snapshot;
        const nAssets = Array.isArray(snap?.assets) ? snap.assets.length : null;
        pushToast({
          runId: w.runId,
          label: w.label,
          status: event.type === 'run_completed' ? 'completed' : 'failed',
          detail:
            event.type === 'run_completed'
              ? nAssets != null
                ? `${nAssets} assets ready across IN + US.`
                : 'The full campaign is ready to review.'
              : 'The run hit an error before finishing.',
        });
      };
    };

    const unsub = subscribeRuns((runs) => {
      for (const w of runs) watch(w);
      // stop streams for runs that were unwatched without toasting
      for (const [id, s] of sources) {
        if (!runs.some((w) => w.runId === id)) {
          s.close();
          sources.delete(id);
        }
      }
    });

    return () => {
      unsub();
      for (const s of sources.values()) s.close();
      sources.clear();
      for (const t of timersRef.current.values()) window.clearTimeout(t);
      timersRef.current.clear();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (toasts.length === 0) return null;

  return (
    <div
      className="pointer-events-none fixed bottom-24 right-4 z-50 flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2 sm:right-6"
      aria-live="polite"
      aria-atomic="false"
    >
      {toasts.map((t) => {
        const ok = t.status === 'completed';
        return (
          <div
            key={t.runId}
            role="status"
            className={cx(
              'toast-in pointer-events-auto overflow-hidden rounded-2xl border shadow-xl backdrop-blur-xl',
              'border-zinc-200 bg-white/90 shadow-zinc-900/10',
              'dark:border-white/10 dark:bg-zinc-900/90 dark:shadow-black/40',
            )}
          >
            <div className="flex items-start gap-3 p-4">
              <span
                className={cx(
                  'mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full',
                  ok
                    ? 'bg-sage-400/15 text-sage-500 dark:text-sage-300'
                    : 'bg-rose-500/15 text-rose-600 dark:text-rose-300',
                )}
              >
                {ok ? (
                  <CheckIcon className="h-4 w-4" />
                ) : (
                  <AlertIcon className="h-4 w-4" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                  {ok ? 'Campaign ready' : 'Run failed'}
                </p>
                <p className="mt-0.5 truncate text-[13px] text-zinc-600 dark:text-zinc-400">
                  <span className="font-medium">{t.label}</span>
                  {' — '}
                  {t.detail}
                </p>
                <div className="mt-2.5 flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      dismiss(t.runId);
                      navigate(`/run/${t.runId}/admin`);
                    }}
                    className="rounded-lg bg-sage-500/15 px-3 py-1.5 text-[13px] font-medium text-sage-700 transition-colors hover:bg-sage-500/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-sage-400 dark:text-sage-200"
                  >
                    {ok ? 'View results' : 'View log'}
                  </button>
                  <button
                    type="button"
                    onClick={() => dismiss(t.runId)}
                    className="rounded-lg px-2 py-1.5 text-[13px] text-zinc-500 transition-colors hover:text-zinc-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-sage-400 dark:text-zinc-400 dark:hover:text-zinc-200"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            </div>
            <div
              className="toast-progress h-0.5 origin-left bg-sage-400/70 dark:bg-sage-300/60"
              style={{ animationDuration: `${DISMISS_MS}ms` }}
              aria-hidden
            />
          </div>
        );
      })}
    </div>
  );
}
