import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import type {
  ConnectionTestRequest,
  ConnectionTestResult,
  ProviderInfo,
} from '../../api/types';
import { settingsApi } from '../../api/client';
import { cx } from '../../lib/cx';
import { TextInput } from './fields';
import { CheckIcon } from '../ui/icons';

const PROVIDER_ACCENT: Record<string, string> = {
  openai: 'bg-zinc-100 text-zinc-900',
  gemini: 'bg-sky-200/80 text-sky-950',
  groq: 'bg-orange-200/80 text-orange-950',
};

function ProviderMark({ id, size }: { id: string; size: 'md' | 'sm' }) {
  const letter = id.charAt(0).toUpperCase();
  return (
    <span
      aria-hidden
      className={cx(
        'flex shrink-0 items-center justify-center rounded-lg font-bold',
        PROVIDER_ACCENT[id] ?? 'bg-zinc-600 text-white',
        size === 'md' ? 'h-9 w-9 text-base' : 'h-6 w-6 text-xs',
      )}
    >
      {letter}
    </span>
  );
}

interface ProviderPickerProps {
  providers: ProviderInfo[];
  value: string;
  onChange: (id: string) => void;
  compact?: boolean;
}

const RADIO_OFFSETS: Record<string, number> = {
  ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1,
};

/** Selectable provider cards (full) or pills (compact per-agent). */
export function ProviderPicker({
  providers,
  value,
  onChange,
  compact = false,
}: ProviderPickerProps) {
  const selectedIndex = Math.max(0, providers.findIndex((provider) => provider.id === value));
  const moveSelection = (event: KeyboardEvent<HTMLDivElement>) => {
    const offset = RADIO_OFFSETS[event.key];
    if (offset === undefined || !providers.length) return;
    event.preventDefault();
    const index = (selectedIndex + offset + providers.length) % providers.length;
    onChange(providers[index].id);
    event.currentTarget.querySelectorAll('button')[index]?.focus();
  };
  if (compact) {
    return (
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Provider" onKeyDown={moveSelection}>
        {providers.map((p, index) => {
          const selected = p.id === value;
          return (
            <button
              key={p.id}
              type="button"
              role="radio"
              aria-checked={selected}
              tabIndex={selectedIndex === index ? 0 : -1}
              onClick={() => onChange(p.id)}
              className={cx(
                'inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500',
                selected
                  ? 'border-sage-400/70 bg-sage-400/15 text-emerald-900 dark:text-sage-200'
                  : 'border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.03] text-zinc-600 dark:text-zinc-400 hover:border-zinc-200 dark:hover:border-white/20 hover:text-zinc-800 dark:hover:text-zinc-200',
              )}
            >
              <ProviderMark id={p.id} size="sm" />
              {p.label}
              {selected && <CheckIcon className="h-3.5 w-3.5" />}
            </button>
          );
        })}
      </div>
    );
  }
  return (
    <div
      className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3"
      role="radiogroup"
      aria-label="Provider"
      onKeyDown={moveSelection}
    >
      {providers.map((p, index) => {
        const selected = p.id === value;
        return (
          <button
            key={p.id}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selectedIndex === index ? 0 : -1}
            onClick={() => onChange(p.id)}
            className={cx(
              'flex min-w-0 items-center gap-3 rounded-xl border p-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500',
              selected
                ? 'border-emerald-600/60 bg-emerald-50 dark:border-sage-400/70 dark:bg-emerald-950/45'
                : 'border-zinc-200 bg-white hover:bg-zinc-50 dark:border-white/[0.08] dark:bg-black/40 dark:hover:border-white/20 dark:hover:bg-black/60',
            )}
          >
            <ProviderMark id={p.id} size="md" />
            <span className="min-w-0">
              <span className="block truncate text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                {p.label}
              </span>
              <span className="mt-0.5 block text-[11px] text-zinc-600 dark:text-zinc-500">
                {p.models.length ? `${p.models.length} suggested ${p.models.length === 1 ? 'model' : 'models'}` : 'Custom model'}
              </span>
            </span>
            {selected && <CheckIcon className="ml-auto h-4 w-4 shrink-0 text-emerald-700 dark:text-sage-300" />}
          </button>
        );
      })}
    </div>
  );
}

interface ModelPickerProps {
  registryModels: string[];
  liveModels: string[] | null;
  live: boolean;
  refreshing: boolean;
  onRefresh: () => void;
  value: string;
  onChange: (model: string) => void;
  id: string;
}

const CUSTOM = '__custom__';

/** Model dropdown: live provider list when available, curated defaults
 *  otherwise, plus "Custom…" free text. ↻ refreshes from the provider. */
export function ModelPicker({
  registryModels,
  liveModels,
  live,
  refreshing,
  onRefresh,
  value,
  onChange,
  id,
}: ModelPickerProps) {
  const models = liveModels ?? registryModels;
  const isCustom = value !== '' && !models.includes(value);
  const [customMode, setCustomMode] = useState(isCustom);

  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between">
        <label htmlFor={`${id}-select`} className="text-xs font-medium text-zinc-700 dark:text-zinc-300">Model</label>
        <button
          type="button"
          onClick={onRefresh}
          disabled={refreshing}
          title={
            live
              ? 'Refresh the model list from the provider'
              : 'Store an API key, then refresh to list this provider\u2019s live models'
          }
          className="inline-flex items-center gap-1 text-[11px] text-zinc-600 dark:text-zinc-500 transition-colors hover:text-emerald-800 dark:hover:text-sage-300 disabled:opacity-60"
        >
          <span className={cx('inline-block', refreshing && 'animate-spin')}>
            ↻
          </span>
          {live ? 'live from provider' : 'curated defaults'}
        </button>
      </div>
      <select
        id={`${id}-select`}
        value={customMode ? CUSTOM : value}
        onChange={(e) => {
          if (e.target.value === CUSTOM) {
            setCustomMode(true);
            onChange('');
          } else {
            setCustomMode(false);
            onChange(e.target.value);
          }
        }}
        className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 focus:border-sage-400 focus:outline-none focus:ring-1 focus:ring-sage-400/40"
      >
        <option value="" disabled>
          Select a model…
        </option>
        {models.map((m) => (
          <option key={m} value={m}>
            {m}
          </option>
        ))}
        <option value={CUSTOM}>Custom…</option>
      </select>
      {customMode && (
        <TextInput
          id={id}
          className="mt-2"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="e.g. llama-3.3-70b-versatile"
          spellCheck={false}
          aria-label="Custom model name"
        />
      )}
    </div>
  );
}

/** Live model list for a provider scope. Fetches once when active;
 *  refresh() bypasses the 10-min server cache. */
export function useLiveModels(providerId: string, active: boolean) {
  const [listing, setListing] = useState<{ provider: string; models: string[]; live: boolean }>();
  const [pendingProvider, setPendingProvider] = useState<string>();
  const latest = useRef(0);

  const load = useCallback(
    async (refresh: boolean) => {
      const request = ++latest.current;
      setPendingProvider(providerId);
      try {
        const { models, live } = await settingsApi.getProviderModels(providerId, refresh);
        if (request === latest.current) setListing({ provider: providerId, models, live });
      } catch {
        if (request === latest.current) setListing(undefined);
      } finally {
        if (request === latest.current) setPendingProvider(undefined);
      }
    },
    [providerId],
  );

  useEffect(() => {
    if (!active) return;
    void load(false);
    return () => { latest.current++; };
  }, [active, load]);

  const current = listing?.provider === providerId ? listing : undefined;
  return {
    models: current?.models ?? null,
    live: current?.live ?? false,
    refreshing: active && pendingProvider === providerId,
    refresh: () => load(true),
  };
}

interface ConnectionTestProps {
  buildRequest: () => ConnectionTestRequest;
  disabled?: boolean;
}

/** "Test connection" button with inline success/error result. */
export function ConnectionTest({ buildRequest, disabled }: ConnectionTestProps) {
  const [state, setState] = useState<
    { kind: 'idle' } | { kind: 'testing' } | { kind: 'done'; result: ConnectionTestResult }
  >({ kind: 'idle' });

  const run = async () => {
    setState({ kind: 'testing' });
    try {
      const result = await settingsApi.testConnection(buildRequest());
      setState({ kind: 'done', result });
    } catch (e) {
      setState({
        kind: 'done',
        result: { ok: false, error: e instanceof Error ? e.message : 'Test failed' },
      });
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={run}
        disabled={disabled || state.kind === 'testing'}
        className={cx(
          'inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors',
          'border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.04] text-zinc-700 dark:text-zinc-300 hover:border-zinc-200 dark:hover:border-white/25 hover:text-zinc-900 dark:hover:text-zinc-100',
          'disabled:cursor-wait disabled:opacity-60',
        )}
      >
        {state.kind === 'testing' ? (
          <>
            <span className="h-3 w-3 animate-spin rounded-full border-2 border-zinc-500 border-t-zinc-600 dark:border-t-zinc-200" />
            Testing…
          </>
        ) : (
          <>⚡ Test connection</>
        )}
      </button>
      {state.kind === 'done' &&
        (state.result.ok ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-sage-400/40 bg-sage-400/10 px-2.5 py-1 text-[11px] font-medium text-emerald-900 dark:text-sage-200">
            ✓ Connected
            {typeof state.result.latency_ms === 'number' &&
              ` · ${state.result.latency_ms}ms`}
            {state.result.model && ` · ${state.result.model}`}
          </span>
        ) : (
          <span className="max-w-full truncate rounded-full border border-rose-400/40 bg-rose-400/10 px-2.5 py-1 text-[11px] font-medium text-rose-900 dark:text-rose-200" title={state.result.error}>
            ✕ {state.result.error ?? 'Failed'}
          </span>
        ))}
    </div>
  );
}
