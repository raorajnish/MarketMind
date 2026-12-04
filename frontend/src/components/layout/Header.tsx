import { Link, useMatch, useNavigate } from 'react-router-dom';
import { Tabs } from '../ui';
import { MoonIcon, SunIcon } from '../ui/icons';
import { useTheme } from '../../lib/theme';
import { cx } from '../../lib/cx';
import { RunHistory } from './RunHistory';

/**
 * App header: brand mark left, Admin/Client role toggle on run routes,
 * "All runs" link right. Theme follows the user's toggle (persisted).
 */
export function Header() {
  const runMatch = useMatch('/run/:id/*');
  const adminMatch = useMatch('/run/:id/admin');
  const navigate = useNavigate();

  const runId = runMatch?.params.id;
  const onRunRoute = !!runId;
  const { theme, toggle } = useTheme();
  const tone = theme;

  return (
    <header
      className={cx(
        'sticky top-0 z-40 border-b',
        tone === 'dark'
          ? 'border-white/[0.08] bg-black/60 backdrop-blur-xl backdrop-saturate-150 shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_8px_24px_rgba(0,0,0,0.3)]'
          : 'border-zinc-200/80 bg-white/85 backdrop-blur',
      )}
    >
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-2 px-3 sm:gap-3 sm:px-6">
        <Link to="/" aria-label="MarketMind AI home" className="flex shrink-0 items-center gap-2.5">
          <img
            src="/favicon.svg"
            alt=""
            className="h-8 w-8 shrink-0"
          />
          <span
            className={cx(
              'text-sm font-semibold tracking-tight',
              onRunRoute && 'hidden min-[460px]:inline',
              tone === 'dark' ? 'text-zinc-50' : 'text-zinc-900',
            )}
          >
            MarketMind AI
          </span>
          <span
            className={cx(
              'hidden rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider sm:inline',
              tone === 'dark'
                ? 'border-zinc-800 text-zinc-500'
                : 'border-zinc-200 text-zinc-400',
            )}
          >
            hackathon build
          </span>
        </Link>

        <div className="flex items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={(event) => toggle(event.currentTarget)}
            aria-label={tone === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
            aria-pressed={tone === 'dark'}
            title={tone === 'dark' ? 'Light theme' : 'Dark theme'}
            className={cx(
              'flex h-8 w-8 items-center justify-center rounded-lg border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-sage-400',
              tone === 'dark'
                ? 'border-white/10 text-zinc-400 hover:bg-white/5 hover:text-zinc-100'
                : 'border-zinc-200 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800',
            )}
          >
            {tone === 'dark' ? (
              <SunIcon className="h-4 w-4" />
            ) : (
              <MoonIcon className="h-4 w-4" />
            )}
          </button>
          <Link
            to="/settings"
            className={cx(
              'text-xs font-medium',
              tone === 'dark'
                ? 'text-zinc-400 hover:text-zinc-200'
                : 'text-zinc-500 hover:text-zinc-800',
            )}
          >
            Settings
          </Link>
          {onRunRoute && (
            <Tabs
              tone={tone}
              ariaLabel="View role"
              value={adminMatch ? 'admin' : 'client'}
              onChange={(v) => navigate(`/run/${runId}/${v}`)}
              options={[
                { value: 'admin', label: 'Admin' },
                { value: 'client', label: 'Client' },
              ]}
            />
          )}
          <RunHistory currentRun={runId} />
        </div>
      </div>
    </header>
  );
}
