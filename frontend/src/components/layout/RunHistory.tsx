import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import type { RunSummary } from '../../api/types';
import { watchRun } from '../../lib/runWatcher';
import { Badge, Button, statusBadge } from '../ui';
import { InboxIcon } from '../ui/icons';

export function RunHistory({ currentRun }: { currentRun?: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [runs, setRuns] = useState<RunSummary[]>();
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [pending, setPending] = useState<string>();

  useEffect(() => {
    if (!open) return;
    let active = true;
    api.getHistory().then(
      (items) => { if (active) setRuns(items); },
      (err) => { if (active) setError(err instanceof Error ? err.message : 'Could not load campaign history.'); },
    );
    return () => { active = false; };
  }, [open, retry]);

  function show() {
    setError('');
    setRuns(undefined);
    dialog.current?.showModal();
    setOpen(true);
  }

  function close() {
    dialog.current?.close();
    setOpen(false);
  }

  async function rerun(run: RunSummary) {
    if (pending) return;
    setPending(run.run_id);
    setError('');
    try {
      const next = await api.rerunCampaign(run.run_id);
      watchRun(next.run_id, run.product_name || 'Campaign');
      close();
      navigate(`/run/${next.run_id}/admin`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not rerun the campaign.');
    } finally {
      setPending(undefined);
    }
  }

  return (
    <>
      <button type="button" onClick={show} aria-label="All runs" aria-haspopup="dialog"
        className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-1.5 py-2 text-xs font-medium text-zinc-700 hover:bg-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:text-zinc-300 dark:hover:bg-zinc-800">
        <InboxIcon className="h-4 w-4" />
        <span className="hidden sm:inline">All runs</span>
      </button>
      <dialog ref={dialog} aria-labelledby="run-history-title" onClose={() => setOpen(false)}
        onClick={(event) => { if (event.target === event.currentTarget) close(); }}
        className="run-history fixed inset-y-0 left-auto right-0 m-0 h-full max-h-none w-full max-w-md border-l border-zinc-200 bg-zinc-50 p-0 text-zinc-900 shadow-xl backdrop:bg-black/45 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-100">
        {open && (
          <div className="flex h-full flex-col">
            <header className="flex items-start justify-between gap-4 border-b border-zinc-200 p-5 dark:border-zinc-800">
              <div>
                <h2 id="run-history-title" className="text-xl font-semibold">Campaign history</h2>
                <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">Open previous results or run a brief again.</p>
              </div>
              <Button size="sm" variant="secondary" onClick={close} autoFocus>Close</Button>
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto p-4">
              {error && (
                <div role="alert" className="mb-3 rounded-lg border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-800 dark:text-rose-200">
                  {error}
                  {!runs && <Button size="sm" variant="ghost" onClick={() => { setError(''); setRetry((n) => n + 1); }}>Retry</Button>}
                </div>
              )}
              {!runs && !error && <p role="status" className="p-2 text-sm">Loading runs…</p>}
              {runs?.length === 0 && <p className="p-2 text-sm">No campaigns yet.</p>}
              <ul className="space-y-2">
                {runs?.map((run) => (
                  <li key={run.run_id} className="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
                    <div className="flex items-start justify-between gap-2">
                      <Link to={`/run/${run.run_id}/admin`} onClick={close}
                        aria-current={run.run_id === currentRun ? 'page' : undefined}
                        className="min-w-0 break-words font-semibold hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500">
                        {run.product_name || 'Untitled campaign'}
                      </Link>
                      <Badge variant={statusBadge(run.status)}>{run.status}</Badge>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <time dateTime={run.created_at} className="text-xs text-zinc-600 dark:text-zinc-400">
                        {new Date(run.created_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
                      </time>
                      {(run.status === 'failed' || run.status === 'completed') && (
                        <Button size="sm" variant="secondary" loading={pending === run.run_id} disabled={!!pending}
                          aria-label={`Rerun ${run.product_name || 'campaign'}`} onClick={() => void rerun(run)}>
                          Rerun
                        </Button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </dialog>
    </>
  );
}
