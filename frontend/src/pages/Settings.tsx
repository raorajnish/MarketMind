import { useCallback, useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react';
import { settingsApi } from '../api/client';
import type {
  AgentInfo,
  AgentProviderSettings,
  CreateKeyRequest,
  KeyVaultEntry,
  ProviderInfo,
  ProviderSettings,
  SettingsResponse,
} from '../api/types';
import { Card } from '../components/ui/Card';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { EmptyState } from '../components/ui/EmptyState';
import {
  Field,
  PasswordInput,
  Switch,
  TempSlider,
  TextInput,
} from '../components/settings/fields';
import {
  ConnectionTest,
  ModelPicker,
  ProviderPicker,
  useLiveModels,
} from '../components/settings/provider';
import { cx } from '../lib/cx';
import { ChevronRightIcon } from '../components/ui/icons';
import { nodeLabel } from '../components/admin/nodes';
import { CompanyProfileForm } from '../components/settings/CompanyProfileForm';

const FALLBACK_PROVIDERS: ProviderInfo[] = [
  { id: 'openai', label: 'ChatGPT / OpenAI', models: ['gpt-4o', 'gpt-4o-mini'] },
  { id: 'gemini', label: 'Gemini', models: ['gemini-3.6-flash', 'gemini-3.8-flash'] },
  { id: 'groq', label: 'Groq', models: ['openai/gpt-oss-20b', 'openai/gpt-oss-120b'] },
  { id: 'huggingface', label: 'Hugging Face', models: ['black-forest-labs/FLUX.1-schnell'] },
  { id: 'agnes', label: 'Agnes AI', models: ['agnes-image-2.1-flash', 'agnes-video-v2.0'] },
];

const FALLBACK_AGENT_NAMES = [
  'market_intel',
  'brand_architect',
  'video_director',
  'social_copywriter',
  'seo_strategist',
  'critic',
  'localization_specialist',
  'visual_designer',
  'account_manager',
];

interface ProviderForm {
  provider: string;
  base_url: string;
  /** Legacy inline-key flow: '' means "keep existing". Unused when the
   *  named key vault is available. */
  api_key: string;
  /** Named vault key id. '' means "no key". */
  key_id: string;
  model: string;
  temperature: number;
}

function toForm(s: ProviderSettings, globalProvider: string): ProviderForm {
  const provider = s.provider || globalProvider || 'groq';
  return {
    provider,
    base_url: s.base_url ?? '',
    api_key: '',
    key_id: s.key_id ?? '',
    model: s.model || (provider === 'gemini' ? 'gemini-3.6-flash' : ''),
    temperature: typeof s.temperature === 'number' ? s.temperature : 0.7,
  };
}

function useProviderDraft(settings: ProviderSettings, fallback: string) {
  const baseline = toForm(settings, fallback);
  const signature = JSON.stringify(baseline);
  const previous = useRef(signature);
  const [form, setForm] = useState(baseline);

  useEffect(() => {
    if (previous.current !== signature) {
      previous.current = signature;
      setForm(baseline);
    }
  }, [baseline, signature]);

  const selectProvider = (provider: string, model = '') => setForm((current) => current.provider === provider
    ? current
    : { ...current, provider, model, key_id: '', api_key: '', base_url: '' });

  return { form, setForm, selectProvider, dirty: JSON.stringify(form) !== signature };
}

/** Build the PUT patch. Vault mode sends key_id (null clears the key);
 *  legacy mode sends api_key ('' keeps the existing key). */
function toPatch(f: ProviderForm, vault: boolean): Record<string, unknown> {
  const base = {
    provider: f.provider,
    base_url: f.base_url,
    model: f.model,
    temperature: f.temperature,
  };
  return vault
    ? { ...base, key_id: f.key_id || null }
    : { ...base, api_key: f.api_key };
}

/** Brief "Saved" confirmation that fades out (timer cleaned up on unmount). */
function useSavedFlag(): [boolean, () => void] {
  const [saved, setSaved] = useState(false);
  const timer = useRef<number | null>(null);
  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    },
    [],
  );
  const flag = useCallback(() => {
    setSaved(true);
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setSaved(false), 2500);
  }, []);
  return [saved, flag];
}

function providerLabel(providers: ProviderInfo[], id: string): string {
  return providers.find((p) => p.id === id)?.label ?? id;
}

/* ------------------------------------------------------------------ */
/* Named key vault                                                      */
/* ------------------------------------------------------------------ */

function KeyVaultSection({
  keys,
  providers,
  onChanged,
}: {
  keys: KeyVaultEntry[];
  providers: ProviderInfo[];
  onChanged: Dispatch<SetStateAction<KeyVaultEntry[]>>;
}) {
  const [name, setName] = useState('');
  const [provider, setProvider] = useState('groq');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [showForm, setShowForm] = useState(false);
  const addButton = useRef<HTMLButtonElement>(null);
  const [adding, setAdding] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, flagSaved] = useSavedFlag();

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !apiKey) {
      setError('Give the key a name and paste the API key.');
      return;
    }
    setAdding(true);
    setError(null);
    try {
      const req: CreateKeyRequest = {
        name: name.trim(),
        provider,
        api_key: apiKey,
      };
      if (baseUrl.trim()) req.base_url = baseUrl.trim();
      const entry = await settingsApi.addKey(req);
      onChanged((current) => [...current, entry]);
      setName('');
      setApiKey('');
      setBaseUrl('');
      setShowForm(false);
      addButton.current?.focus();
      flagSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Add key failed');
    } finally {
      setAdding(false);
    }
  };

  const remove = async (entry: KeyVaultEntry) => {
    if (
      !window.confirm(
        `Delete "${entry.name}"? You will need to enter its value again to restore it.`,
      )
    )
      return;
    setDeletingId(entry.id);
    setError(null);
    try {
      await settingsApi.deleteKey(entry.id);
      onChanged((current) => current.filter((key) => key.id !== entry.id));
    } catch (err) {
      // 400 "still referenced" arrives here via the backend's detail field.
      setError(err instanceof Error ? err.message : 'Delete failed');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <Card className="p-5 sm:p-6">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">API keys</h2>
          <p className="mt-0.5 text-xs text-zinc-600 dark:text-zinc-400">
            Name your keys once, then attach them to the global or per-agent
            provider configs below. Key values are never shown again after
            saving.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {saved && <span role="status"><Badge variant="success">Key saved</Badge></span>}
          <button ref={addButton} type="button" aria-expanded={showForm} aria-controls={showForm ? 'add-key-form' : undefined}
            onClick={() => setShowForm((visible) => !visible)}
            className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-semibold text-zinc-800 hover:bg-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:border-zinc-700 dark:text-zinc-200 dark:hover:bg-zinc-800">
            {showForm ? 'Hide form' : 'Add API key'}
          </button>
        </div>
      </div>

      {showForm && <form id="add-key-form" onSubmit={add} className="mt-4 grid gap-3 rounded-xl border border-zinc-200 bg-zinc-50 p-4 dark:border-zinc-800 dark:bg-zinc-900/60 sm:grid-cols-2">
        <Field label="Key name">
          <TextInput
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder='e.g. "Groq main"'
            autoComplete="off"
            autoFocus
            required
            aria-label="Key name"
          />
        </Field>
        <Field label="Provider">
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            aria-label="Key provider"
            className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 focus:border-sage-400 focus:outline-none focus:ring-1 focus:ring-sage-400/40"
          >
            {providers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label="API key"
          hint="Stored server-side, never displayed again."
          className="sm:col-span-2"
        >
          <PasswordInput
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder="Paste the API key…"
            aria-label="API key value"
            required
          />
        </Field>
        <details className="sm:col-span-2" open={provider === 'custom' || undefined}>
          <summary className="cursor-pointer text-sm font-medium text-zinc-700 dark:text-zinc-300">Custom endpoint</summary>
          <Field label="Base URL" className="mt-3">
          <TextInput
            value={baseUrl}
            onChange={(e) => setBaseUrl(e.target.value)}
            placeholder="Blank = provider default"
            spellCheck={false}
            autoComplete="off"
            aria-label="Base URL override"
            required={provider === 'custom'}
          />
          </Field>
        </details>
        <div className="flex justify-end sm:col-span-2">
          <Button type="submit" size="sm" loading={adding}>
            Save API key
          </Button>
        </div>
      </form>}

      {error && (
        <p role="alert" className="mt-3 text-xs text-rose-700 dark:text-rose-400">
          {error}
        </p>
      )}

      <div className="mt-5 border-t border-zinc-200 dark:border-zinc-800 pt-4">
        {keys.length === 0 ? (
          <p className="py-2 text-sm text-zinc-600 dark:text-zinc-400">
            No saved keys. Add a key to connect your provider.
          </p>
        ) : (
          <ul className="divide-y divide-zinc-200 dark:divide-zinc-800/70">
            {keys.map((k) => (
              <li
                key={k.id}
                className="flex items-center justify-between gap-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
                    {k.name}
                  </div>
                  <div className="mt-0.5 text-xs text-zinc-600 dark:text-zinc-500">
                    {providerLabel(providers, k.provider)}
                    {k.base_url && (
                      <span className="font-mono"> · {k.base_url}</span>
                    )}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-3">
                  <span
                    className="font-mono text-sm tracking-widest text-zinc-600 dark:text-zinc-500"
                    aria-label="Key value hidden"
                  >
                    ••••••••
                  </span>
                  <button
                    type="button"
                    onClick={() => remove(k)}
                    disabled={deletingId === k.id}
                    aria-label={`Delete key ${k.name}`}
                    className="rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.04] px-3 py-1.5 text-xs font-medium text-zinc-600 dark:text-zinc-400 transition-colors hover:border-rose-400/40 hover:text-rose-900 dark:hover:text-rose-200 disabled:opacity-60"
                  >
                    {deletingId === k.id ? '…' : 'Delete'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

/** Key picker used when the vault is available: dropdown of saved key
 *  names, grouped by provider. "No key" clears the selection. */
function KeySelect({
  id,
  keys,
  providers,
  value,
  onChange,
}: {
  id: string;
  keys: KeyVaultEntry[];
  providers: ProviderInfo[];
  value: string;
  onChange: (id: string) => void;
}) {
  const groups = providers
    .map((p) => ({ ...p, keys: keys.filter((k) => k.provider === p.id) }))
    .filter((g) => g.keys.length > 0);
  const orphans = keys.filter(
    (k) => !providers.some((p) => p.id === k.provider),
  );

  return (
    <Field
      label="API key"
      hint={
        keys.length === 0
          ? 'No saved keys for this provider.'
          : 'Pick a saved key. Key values are never displayed.'
      }
    >
      <select
        id={id}
        aria-label="API key"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={keys.length === 0}
        className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 focus:border-sage-400 focus:outline-none focus:ring-1 focus:ring-sage-400/40 disabled:opacity-50"
      >
        <option value="">No key</option>
        {groups.map((g) => (
          <optgroup key={g.id} label={g.label}>
            {g.keys.map((k) => (
              <option key={k.id} value={k.id}>
                {k.name}
              </option>
            ))}
          </optgroup>
        ))}
        {orphans.map((k) => (
          <option key={k.id} value={k.id}>
            {k.name} ({k.provider})
          </option>
        ))}
      </select>
    </Field>
  );
}

/** Legacy inline key field (pre-vault fallback). */
function KeyField({
  keySet,
  value,
  onChange,
  onClear,
  clearing,
  id,
}: {
  keySet: boolean;
  value: string;
  onChange: (v: string) => void;
  onClear: () => void;
  clearing: boolean;
  id: string;
}) {
  return (
    <Field
      label="API key"
      hint={
        keySet
          ? 'A key is stored. Leave blank to keep it, or type a new one to replace it.'
          : 'No key stored yet. Keys are saved server-side and never displayed.'
      }
    >
      <div className="flex gap-2">
        <PasswordInput
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={keySet ? '•••••••• (saved)' : 'Enter API key…'}
          className="flex-1"
        />
        {keySet && (
          <button
            type="button"
            onClick={onClear}
            disabled={clearing}
            className="shrink-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.04] px-3 py-2 text-xs font-medium text-zinc-600 dark:text-zinc-400 transition-colors hover:border-rose-400/40 hover:text-rose-900 dark:hover:text-rose-200 disabled:opacity-60"
          >
            {clearing ? '…' : 'Clear'}
          </button>
        )}
      </div>
    </Field>
  );
}

function GlobalCard({
  settings,
  providers,
  keys,
  vaultAvailable,
  onSaved,
}: {
  settings: SettingsResponse;
  providers: ProviderInfo[];
  keys: KeyVaultEntry[];
  vaultAvailable: boolean;
  onSaved: (s: SettingsResponse) => void;
}) {
  const { form, setForm, selectProvider, dirty } = useProviderDraft(settings.global, 'groq');
  const [saving, setSaving] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [saved, flagSaved] = useSavedFlag();
  const [error, setError] = useState<string | null>(null);

  const liveModels = useLiveModels(form.provider, true);
  const registryModels =
    providers.find((p) => p.id === form.provider)?.models ?? [];

  const set = (k: keyof ProviderForm) => (v: string | number) =>
    setForm({ ...form, [k]: v });

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await settingsApi.updateSettings(
        'global',
        toPatch(form, vaultAvailable),
      );
      onSaved(updated);
      setForm((f) => ({ ...f, api_key: '' }));
      flagSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const clearKey = async () => {
    setClearing(true);
    setError(null);
    try {
      const updated = await settingsApi.updateSettings('global', {
        api_key: null,
      });
      onSaved(updated);
      flagSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Clear failed');
    } finally {
      setClearing(false);
    }
  };

  return (
    <Card className="p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-zinc-900 dark:text-zinc-100">
            Default provider
          </h2>
          <p className="mt-0.5 text-xs text-zinc-600 dark:text-zinc-400">
            Default LLM provider for all agents unless overridden below.
            Agents inherit the global key while their override is off.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {settings.global.key_set ? (
            <Badge variant="success">Key configured</Badge>
          ) : (
            <Badge variant="warning">No key configured</Badge>
          )}
          {saved && <Badge variant="success">Saved</Badge>}
        </div>
      </div>

      <ProviderPicker
        providers={providers}
        value={form.provider}
        onChange={(provider) => selectProvider(provider, providers.find((item) => item.id === provider)?.models[0])}
      />

      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <ModelPicker
          key={form.provider}
          registryModels={registryModels}
          liveModels={liveModels.models}
          live={liveModels.live}
          refreshing={liveModels.refreshing}
          onRefresh={liveModels.refresh}
          value={form.model}
          onChange={(m) => set('model')(m)}
          id="model-global"
        />
        {vaultAvailable ? (
          <KeySelect
            id="key-global"
            keys={keys.filter((key) => key.provider === form.provider)}
            providers={providers}
            value={form.key_id}
            onChange={(v) => set('key_id')(v)}
          />
        ) : (
          <KeyField
            id="key-global"
            keySet={settings.global.key_set}
            value={form.api_key}
            onChange={(v) => set('api_key')(v)}
            onClear={clearKey}
            clearing={clearing}
          />
        )}
      </div>

      <div className="mt-4">
        <ConnectionTest
          buildRequest={() =>
            vaultAvailable
              ? {
                  provider: form.provider,
                  model: form.model || undefined,
                  key_id: form.key_id || undefined,
                }
              : {
                  provider: form.provider,
                  model: form.model || undefined,
                  api_key: form.api_key || undefined,
                }
          }
        />
      </div>

      <div className="mt-4">
        <span className="mb-1.5 block text-xs font-medium text-zinc-700 dark:text-zinc-300">
          Temperature
        </span>
        <TempSlider
          value={form.temperature}
          onChange={(v) => set('temperature')(v)}
        />
      </div>

      <details className="mt-4 rounded-lg border border-zinc-200 dark:border-white/[0.08] bg-zinc-100/80 dark:bg-black/30 px-3 py-2">
        <summary className="cursor-pointer text-xs font-medium text-zinc-600 dark:text-zinc-400 hover:text-zinc-800 dark:hover:text-zinc-200">
          Advanced: custom base URL
        </summary>
        <div className="mt-2 pb-1">
          <TextInput
            value={form.base_url}
            onChange={(e) => set('base_url')(e.target.value)}
            placeholder="Auto-derived from provider — leave blank"
            spellCheck={false}
            aria-label="Custom base URL override"
          />
          <p className="mt-1 text-[11px] text-zinc-600 dark:text-zinc-500">
            Overrides the provider's default endpoint. Blank = automatic.
          </p>
        </div>
      </details>

      {error && <p role="alert" className="mt-3 text-xs text-rose-700 dark:text-rose-400">{error}</p>}
      <div className="mt-5 flex items-center justify-between gap-3 border-t border-zinc-200 pt-4 dark:border-zinc-800">
        <p className="text-xs text-zinc-600 dark:text-zinc-400" role="status">
          {dirty ? 'Unsaved changes' : 'Applies to new campaign runs.'}
        </p>
        <Button size="sm" loading={saving} disabled={!dirty} onClick={save}>
          Save defaults
        </Button>
      </div>
    </Card>
  );
}

function AgentCard({
  name,
  cfg,
  providers,
  globalProvider,
  keys,
  vaultAvailable,
  onSaved,
}: {
  name: string;
  cfg: AgentProviderSettings;
  providers: ProviderInfo[];
  globalProvider: string;
  keys: KeyVaultEntry[];
  vaultAvailable: boolean;
  onSaved: (s: SettingsResponse) => void;
}) {
  const { form, setForm, selectProvider, dirty } = useProviderDraft(cfg, globalProvider);
  const [saving, setSaving] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [saved, flagSaved] = useSavedFlag();
  const [error, setError] = useState<string | null>(null);

  const liveModels = useLiveModels(form.provider, !cfg.use_global);
  const registryModels =
    providers.find((p) => p.id === form.provider)?.models ?? [];

  const set = (k: keyof ProviderForm) => (v: string | number) =>
    setForm({ ...form, [k]: v });

  const toggleGlobal = async (useGlobal: boolean) => {
    setToggling(true);
    setError(null);
    try {
      const updated = await settingsApi.updateSettings(
        'agent',
        { use_global: useGlobal },
        name,
      );
      onSaved(updated);
      flagSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setToggling(false);
    }
  };

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await settingsApi.updateSettings(
        'agent',
        toPatch(form, vaultAvailable),
        name,
      );
      onSaved(updated);
      setForm((f) => ({ ...f, api_key: '' }));
      flagSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const clearKey = async () => {
    setClearing(true);
    setError(null);
    try {
      const updated = await settingsApi.updateSettings(
        'agent',
        { api_key: null },
        name,
      );
      onSaved(updated);
      flagSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Clear failed');
    } finally {
      setClearing(false);
    }
  };

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            {nodeLabel(name)}
          </span>
          {!cfg.use_global && cfg.key_set ? (
            <Badge variant="success">key set ✓</Badge>
          ) : !cfg.use_global ? (
            <Badge variant="warning">no key</Badge>
          ) : <Badge>Inherits defaults</Badge>}
          {saved && <Badge variant="success">Saved</Badge>}
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-zinc-600 dark:text-zinc-400">Use global settings</span>
          <Switch
            checked={cfg.use_global}
            onChange={toggleGlobal}
            label={`Use global settings for ${name}`}
            disabled={toggling}
          />
          {toggling && (
            <span className="text-[11px] text-zinc-600 dark:text-zinc-500">saving…</span>
          )}
        </div>
      </div>

      {!cfg.use_global && (
        <div className="mt-4 space-y-4 border-t border-zinc-200 dark:border-zinc-800 pt-4">
          <ProviderPicker
            compact
            providers={providers}
            value={form.provider}
            onChange={(provider) => selectProvider(provider, providers.find((item) => item.id === provider)?.models[0])}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <ModelPicker
              key={form.provider}
              registryModels={registryModels}
              liveModels={liveModels.models}
              live={liveModels.live}
              refreshing={liveModels.refreshing}
              onRefresh={liveModels.refresh}
              value={form.model}
              onChange={(m) => set('model')(m)}
              id={`model-${name}`}
            />
            {vaultAvailable ? (
              <KeySelect
                id={`key-${name}`}
                keys={keys.filter((key) => key.provider === form.provider)}
                providers={providers}
                value={form.key_id}
                onChange={(v) => set('key_id')(v)}
              />
            ) : (
              <KeyField
                id={`key-${name}`}
                keySet={cfg.key_set}
                value={form.api_key}
                onChange={(v) => set('api_key')(v)}
                onClear={clearKey}
                clearing={clearing}
              />
            )}
          </div>
          <ConnectionTest
            buildRequest={() =>
              vaultAvailable
                ? {
                    agent: name,
                    provider: form.provider,
                    model: form.model || undefined,
                    key_id: form.key_id || undefined,
                  }
                : {
                    agent: name,
                    provider: form.provider,
                    model: form.model || undefined,
                    api_key: form.api_key || undefined,
                  }
            }
          />
          <div>
            <span className="mb-1.5 block text-xs font-medium text-zinc-700 dark:text-zinc-300">
              Temperature
            </span>
            <TempSlider
              value={form.temperature}
              onChange={(v) => set('temperature')(v)}
            />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-zinc-600 dark:text-zinc-400" role="status">{dirty ? 'Unsaved changes' : ''}</span>
            <Button size="sm" loading={saving} disabled={!dirty} onClick={save}>
              Save override
            </Button>
          </div>
        </div>
      )}
      {error && <p role="alert" className="mt-3 text-xs text-rose-700 dark:text-rose-400">{error}</p>}
    </Card>
  );
}

function RegistrySection({ agents }: { agents: AgentInfo[] | null }) {
  const [open, setOpen] = useState<string | null>(null);

  if (agents === null) {
    return (
      <Card className="p-5">
        <Skeleton className="h-5 w-40" />
        <div className="mt-4 space-y-2">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      </Card>
    );
  }

  if (agents.length === 0) {
    return (
      <EmptyState
        title="Agent registry unavailable"
        description="The backend did not return an agent list (GET /api/agents may not be implemented yet)."
      />
    );
  }

  return (
    <Card className="overflow-hidden">
      <div className="border-b border-zinc-200 dark:border-zinc-800 px-5 py-4">
        <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">Agent registry</h2>
        <p className="mt-0.5 text-xs text-zinc-600 dark:text-zinc-400">
          Every agent's role and full system prompt. Read-only.
        </p>
      </div>
      <div>
        {agents.map((a) => {
          const isOpen = open === a.name;
          return (
            <div
              key={a.name}
              className="border-b border-zinc-200 dark:border-zinc-800/70 last:border-0"
            >
              <button
                type="button"
                onClick={() => setOpen(isOpen ? null : a.name)}
                aria-expanded={isOpen}
                className="flex w-full items-center justify-between gap-3 px-5 py-3.5 text-left transition-colors hover:bg-zinc-100 dark:hover:bg-zinc-800/40"
              >
                <div className="min-w-0">
                  <div className="font-mono text-sm font-medium text-zinc-900 dark:text-zinc-100">
                    {a.name}
                  </div>
                  <div className="mt-0.5 truncate text-xs text-zinc-600 dark:text-zinc-400">
                    {a.role}
                  </div>
                </div>
                <svg
                  viewBox="0 0 16 16"
                  aria-hidden
                  className={cx(
                    'h-4 w-4 shrink-0 text-zinc-600 dark:text-zinc-500 transition-transform',
                    isOpen && 'rotate-180',
                  )}
                >
                  <path
                    d="M4 6l4 4 4-4"
                    stroke="currentColor"
                    strokeWidth="1.5"
                    fill="none"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
              {isOpen && (
                <div className="px-5 pb-4">
                  <pre className="max-h-80 overflow-auto rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap text-zinc-700 dark:text-zinc-300">
                    {a.system_prompt}
                  </pre>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </Card>
  );
}

export default function Settings() {
  const [agentQuery, setAgentQuery] = useState('');
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [providers, setProviders] = useState<ProviderInfo[]>(FALLBACK_PROVIDERS);
  const [registry, setRegistry] = useState<AgentInfo[] | null>(null);
  const [keys, setKeys] = useState<KeyVaultEntry[]>([]);
  const [vaultAvailable, setVaultAvailable] = useState(true);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const s = await settingsApi.getSettings();
      setSettings(s);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load settings');
      setLoading(false);
      return;
    }
    const [providerResult, agentResult, keyResult] = await Promise.allSettled([
      settingsApi.getProviders(), settingsApi.getAgents(), settingsApi.listKeys(),
    ]);
    if (providerResult.status === 'fulfilled') setProviders(providerResult.value);
    setRegistry(agentResult.status === 'fulfilled' ? agentResult.value : []);
    setKeys(keyResult.status === 'fulfilled' ? keyResult.value : []);
    setVaultAvailable(keyResult.status === 'fulfilled');
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const agentNames =
    settings && settings.agent_names.length > 0
      ? settings.agent_names
      : FALLBACK_AGENT_NAMES;

  const query = agentQuery.trim().toLowerCase();
  const matches = (name: string) => !query || name.includes(query) || nodeLabel(name).toLowerCase().includes(query);
  const overrides = agentNames.filter((name) => settings?.agents[name]?.use_global === false).length;
  const sections = [
    { id: 'company-profile', label: 'Company profile' },
    { id: 'default-provider', label: 'Default provider' },
    ...(vaultAvailable ? [{ id: 'api-keys', label: 'API keys' }] : []),
    { id: 'agent-overrides', label: 'Agent overrides' },
    { id: 'agent-registry', label: 'Agent registry' },
  ];

  return (
    <main className="min-h-screen bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="mx-auto max-w-7xl px-4 pb-20 pt-6 sm:px-6 sm:pt-9">
        <header className="mb-6 rounded-2xl border border-emerald-900/10 bg-emerald-50/70 p-5 dark:border-emerald-400/15 dark:bg-emerald-950/35 sm:p-7">
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Settings</h1>
          <p className="mt-2 max-w-xl text-sm text-zinc-600 dark:text-zinc-300">
            Manage your company profile, model providers, API keys, and agent overrides.
          </p>
          {settings && (
            <dl className="mt-5 flex flex-wrap gap-x-7 gap-y-3 text-sm">
              <div><dt className="text-xs text-zinc-600 dark:text-zinc-400">Default provider</dt><dd className="font-semibold">{providerLabel(providers, settings.global.provider)}</dd></div>
              {vaultAvailable && <div><dt className="text-xs text-zinc-600 dark:text-zinc-400">Saved keys</dt><dd className="font-semibold">{keys.length}</dd></div>}
              <div><dt className="text-xs text-zinc-600 dark:text-zinc-400">Agent overrides</dt><dd className="font-semibold">{overrides} of {agentNames.length}</dd></div>
            </dl>
          )}
        </header>

        {loading ? (
          <Card className="space-y-4 p-6">
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-14 w-full" />
          </Card>
        ) : error || !settings ? (
          <EmptyState
            title="Could not load settings"
            description={error ?? 'Unknown error'}
            action={<Button size="sm" variant="secondary" onClick={load}>Retry</Button>}
          />
        ) : (
          <div className="grid min-w-0 gap-5 lg:grid-cols-[12rem_minmax(0,1fr)]">
            <aside className="min-w-0">
              <nav aria-label="Settings sections" className="flex gap-1 overflow-x-auto rounded-xl border border-zinc-200 bg-white p-1.5 dark:border-zinc-800 dark:bg-zinc-900 lg:sticky lg:top-20 lg:flex-col">
                {sections.map((section) => (
                  <a key={section.id} href={`#${section.id}`} className="flex shrink-0 items-center justify-between gap-1.5 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-indigo-500 dark:text-zinc-200 dark:hover:bg-zinc-800">
                    {section.label}
                    <ChevronRightIcon className="hidden h-3.5 w-3.5 text-zinc-400 lg:block" />
                  </a>
                ))}
              </nav>
            </aside>
            <div className="min-w-0 space-y-7">
              <section id="company-profile" aria-labelledby="company-profile-heading" className="scroll-mt-20">
                <CompanyProfileForm />
              </section>
              <section id="default-provider" aria-label="Default provider" className="scroll-mt-20">
                <GlobalCard settings={settings} providers={providers} keys={keys} vaultAvailable={vaultAvailable} onSaved={setSettings} />
              </section>
              {vaultAvailable && (
                <section id="api-keys" aria-label="API keys" className="scroll-mt-20">
                  <KeyVaultSection keys={keys} providers={providers} onChanged={setKeys} />
                </section>
              )}
              <section id="agent-overrides" aria-labelledby="agent-overrides-heading" className="scroll-mt-20">
                <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <h2 id="agent-overrides-heading" className="text-lg font-semibold">Agent overrides</h2>
                    <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">Turn off inheritance to configure an agent individually.</p>
                  </div>
                  <div className="w-full sm:max-w-56">
                    <TextInput type="search" aria-label="Find an agent" placeholder="Find an agent" value={agentQuery} onChange={(event) => setAgentQuery(event.target.value)} />
                  </div>
                </div>
                {!agentNames.some(matches) && <EmptyState title="No matching agents" />}
                <div className="space-y-2">
                  {agentNames.map((name) => (
                    <div key={name} hidden={!matches(name)}>
                      <AgentCard
                        name={name}
                        cfg={settings.agents[name] ?? { ...settings.global, use_global: true }}
                        providers={providers}
                        globalProvider={settings.global.provider || 'groq'}
                        keys={keys}
                        vaultAvailable={vaultAvailable}
                        onSaved={setSettings}
                      />
                    </div>
                  ))}
                </div>
              </section>
              <section id="agent-registry" aria-label="Agent registry" className="scroll-mt-20">
                <RegistrySection agents={registry} />
              </section>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
