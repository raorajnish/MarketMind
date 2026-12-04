/**
 * Module-level registry of campaign runs the UI should watch for completion.
 * BriefForm registers a run right after POST /api/campaigns; the global
 * <RunToasts/> host subscribes and opens one SSE stream per watched run.
 * In-memory only — a page reload drops the watch list (no stale toasts).
 */

export interface WatchedRun {
  runId: string;
  label: string;
}

type Listener = (runs: WatchedRun[]) => void;

const watched = new Map<string, WatchedRun>();
const listeners = new Set<Listener>();

function notify() {
  const list = [...watched.values()];
  for (const l of listeners) l(list);
}

/** Start watching a run for its terminal event. Idempotent per runId. */
export function watchRun(runId: string, label: string) {
  if (!runId || watched.has(runId)) return;
  watched.set(runId, { runId, label: label || 'Campaign' });
  notify();
}

/** Stop watching (called after the toast fires or on demand). */
export function unwatchRun(runId: string) {
  if (watched.delete(runId)) notify();
}

export function subscribeRuns(listener: Listener): () => void {
  listeners.add(listener);
  listener([...watched.values()]);
  return () => {
    listeners.delete(listener);
  };
}
