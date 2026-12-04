import { useEffect, useRef, useState } from 'react';
import { shareApi } from '../api/client';
import { copyText } from '../lib/copy';
import { cx } from '../lib/cx';
import { Button } from './ui';
import { CheckIcon, ShareIcon } from './ui/icons';

type ShareState = 'idle' | 'working' | 'copied' | 'error';

/**
 * "Share" button for the client view hero. Creates a shareable client link
 * via POST /api/campaigns/{run_id}/share, copies the full URL to the
 * clipboard, and shows a brief confirmation. Errors surface inline.
 */
export function ShareButton({ runId }: { runId: string }) {
  const [state, setState] = useState<ShareState>('idle');
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    },
    [],
  );

  async function onShare() {
    if (state === 'working') return;
    setState('working');
    setError(null);
    try {
      const { url } = await shareApi.createShare(runId);
      const full = `${window.location.origin}${url}`;
      const ok = await copyText(full);
      if (!ok) {
        setError('Link created, but the clipboard refused it — copy it manually.');
        setState('error');
        return;
      }
      setState('copied');
      timer.current = window.setTimeout(() => setState('idle'), 2600);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : 'Could not create a share link.',
      );
      setState('error');
    }
  }

  return (
    <span className="inline-flex items-center gap-2">
      <Button
       
        variant="secondary"
        size="sm"
        loading={state === 'working'}
        onClick={onShare}
        aria-live="polite"
        className={cx(state === 'copied' && 'border-emerald-300 text-emerald-700 dark:text-emerald-300')}
      >
        {state === 'copied' ? (
          <CheckIcon className="h-3.5 w-3.5" />
        ) : (
          <ShareIcon className="h-3.5 w-3.5" />
        )}
        {state === 'copied'
          ? 'Link copied'
          : state === 'working'
            ? 'Creating link…'
            : 'Share'}
      </Button>
      {state === 'error' && error && (
        <span role="alert" className="max-w-[220px] text-xs text-rose-600">
          {error}
        </span>
      )}
    </span>
  );
}
