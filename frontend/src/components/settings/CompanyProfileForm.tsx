import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../../api/client';
import type { CompanyProfile } from '../../api/types';
import { Button, Card, Skeleton } from '../ui';
import { Field, TextInput } from './fields';

const fields = [
  { key: 'name', label: 'Company name', max: 150, rows: 0 },
  { key: 'website', label: 'Website', max: 500, rows: 0 },
  { key: 'description', label: 'What the company does', max: 2000, rows: 3 },
  { key: 'audience', label: 'Core audience', max: 500, rows: 0 },
  { key: 'brand_voice', label: 'Brand voice', max: 1000, rows: 0 },
  { key: 'guardrails', label: 'Claims or language to avoid', max: 1000, rows: 2 },
] as const;

export function CompanyProfileForm() {
  const [draft, setDraft] = useState<CompanyProfile>();
  const [original, setOriginal] = useState<CompanyProfile>();
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    api.getCompanyProfile(request.signal).then((profile) => {
      setDraft(profile);
      setOriginal(profile);
    }, (err) => {
      if (!request.signal.aborted) setError(err instanceof Error ? err.message : 'Could not load the profile.');
    });
    return () => request.abort();
  }, [retry]);

  const dirty = !!draft && fields.some(({ key }) => draft[key] !== original?.[key]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || !dirty || saving) return;
    setSaving(true);
    setError('');
    try {
      const profile = await api.saveCompanyProfile(draft);
      setDraft(profile);
      setOriginal(profile);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save the profile.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="p-5 sm:p-6">
      <h2 id="company-profile-heading" className="text-lg font-semibold">Company profile</h2>
      <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
        New campaigns use this profile as brand context. Leave any field blank if it doesn’t apply.
      </p>
      {error && <p className="mt-3 text-sm text-rose-700 dark:text-rose-300" role="alert">{error}</p>}
      {!draft && (error
        ? <Button className="mt-3" size="sm" variant="secondary" onClick={() => { setError(''); setRetry((n) => n + 1); }}>Retry</Button>
        : <Skeleton className="mt-4 h-20 w-full" />)}
      {draft && (
        <form className="mt-4" onSubmit={save}>
          <fieldset disabled={saving} className="grid min-w-0 gap-3 sm:grid-cols-2">
            {fields.map(({ key, label, max, rows }) => {
              const onChange = (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
                setDraft({ ...draft, [key]: event.target.value });
                setSaved(false);
              };
              return (
                <Field key={key} label={label} className={rows ? 'sm:col-span-2' : undefined}>
                  {rows ? (
                    <textarea value={draft[key]} rows={rows} maxLength={max} onChange={onChange}
                      className="block w-full resize-y rounded-lg border border-zinc-300 bg-zinc-100 px-3 py-2 text-sm focus:border-sage-400 focus:outline-none focus:ring-1 focus:ring-sage-400/40 dark:border-zinc-700 dark:bg-zinc-900" />
                  ) : (
                    <TextInput type={key === 'website' ? 'url' : 'text'} value={draft[key]} maxLength={max} onChange={onChange} />
                  )}
                </Field>
              );
            })}
          </fieldset>
          <div className="mt-4 flex items-center justify-between gap-3 border-t border-zinc-200 pt-3 dark:border-zinc-800">
            <span role="status" className="text-xs text-zinc-600 dark:text-zinc-400">{saved ? 'Profile saved' : dirty ? 'Unsaved changes' : ''}</span>
            <Button type="submit" size="sm" loading={saving} disabled={!dirty}>Save profile</Button>
          </div>
        </form>
      )}
    </Card>
  );
}
