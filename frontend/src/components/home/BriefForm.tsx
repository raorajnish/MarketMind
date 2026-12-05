import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import type { Brief } from '../../api/types';
import { watchRun } from '../../lib/runWatcher';
import { Button, Card } from '../ui';
import { ArrowRightIcon, ChevronRightIcon } from '../ui/icons';
import { cx } from '../../lib/cx';

const inputClass =
  'w-full rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-500 transition-colors focus:border-sage-400 focus:outline-none focus:ring-1 focus:ring-sage-400';

const labelClass =
  'mb-1 block text-xs font-medium text-zinc-700 dark:text-zinc-300';

const disclosureClass = 'group min-w-0 rounded-lg border border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-950/60';
const summaryClass = 'flex cursor-pointer list-none items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium text-zinc-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-sage-400 dark:text-zinc-200 [&::-webkit-details-marker]:hidden';

function RequiredMark() {
  return (
    <span className="ml-1 text-emerald-700 dark:text-sage-400" aria-hidden>
      *
    </span>
  );
}

const defaultLaunchWindow = () =>
  new Date(Date.now() + 30 * 864e5).toISOString().slice(0, 10);

interface BriefTemplate {
  id: string;
  label: string;
  brief: Brief;
}

const TEMPLATES: BriefTemplate[] = [
  {
    id: 'biofertilizer',
    label: 'DhartiJeev — bio-fertilizer for living soil (IN)',
    brief: {
      product_name: 'DhartiJeev Bio-Fertilizer',
      description:
        'Organic bio-fertilizer with mycorrhiza and nitrogen-fixing microbes — rebuilds dead soil, cuts urea dependence by 40%. 5 kg pack covers one acre for a season; Rs. 899. Certified organic, safe for food crops.',
      target_audience: 'Smallholder farmers 30–55 across India, FPO members',
      tone_hints: 'earthy, trustworthy, science-backed — soil is alive, not a factory floor',
      launch_window: defaultLaunchWindow(),
      video_duration: 15,
    },
  },
  {
    id: 'irrigation',
    label: 'NeerDrip — smart drip kit for small farms (IN + US)',
    brief: {
      product_name: 'NeerDrip Smart Drip Kit',
      description:
        'DIY drip-irrigation kit with soil-moisture sensor and app scheduling — saves 60% water, installs in a day with no technician. Starter kit for 1 acre at Rs. 14,999; solar pump bundle available.',
      target_audience: 'Small and marginal farmers in India + hobby farms and market gardens in the US',
      tone_hints: 'practical, empowering, every-drop-counts — never preachy',
      launch_window: defaultLaunchWindow(),
      video_duration: 15,
    },
  },
  {
    id: 'subscription',
    label: 'KhetSeThali — farm-to-door produce box (IN)',
    brief: {
      product_name: 'KhetSeThali Weekly Box',
      description:
        'Weekly farm-to-door box of seasonal vegetables and fruits, harvested within 24 hours of delivery. Partnered with 120 farmers near Pune; Rs. 499/week for a family box. Zero cold storage, full farmer traceability.',
      target_audience: 'Urban families 25–45 in Indian metros, health-conscious parents',
      tone_hints: 'fresh, honest, farmer-first — know the hands that grew your food',
      launch_window: defaultLaunchWindow(),
      video_duration: 15,
    },
  },
  {
    id: 'drone',
    label: 'AasmanSpray — agri-drone spraying service (IN)',
    brief: {
      product_name: 'AasmanSpray Drone Service',
      description:
        'On-demand agri-drone crop spraying — covers 10 acres a day with precision dosing, 90% less water than manual spraying. Rs. 400/acre; book via missed call or app. Trained local pilots, DGCA-compliant.',
      target_audience: 'Farmers 25–50 in Punjab, Maharashtra and Andhra Pradesh',
      tone_hints: 'bold, modern-kisan pride, sky-is-the-limit — technology that respects the farmer',
      launch_window: defaultLaunchWindow(),
      video_duration: 15,
    },
  },
  {
    id: 'seeds',
    label: 'BeejKhazana — heirloom native seeds (IN + US)',
    brief: {
      product_name: 'BeejKhazana Heirloom Seeds',
      description:
        'Curated collection of 200+ heirloom and native seed varieties — desi tomatoes, black rice, heritage chillies. Open-pollinated, chemical-free, with grow-along guides. Starter collections from Rs. 299.',
      target_audience: 'Home gardeners and seed-savers in India + US heirloom gardening community',
      tone_hints: 'nostalgic, biodiversity-proud, seed-as-heritage — every packet tells an origin story',
      launch_window: defaultLaunchWindow(),
      video_duration: 15,
    },
  },
];

/**
 * The campaign brief form — the page's core CTA. Submits the brief to
 * POST /api/campaigns and hands the user to the live admin console.
 */
export default function BriefForm() {
  const navigate = useNavigate();
  const [form, setForm] = useState<Brief>({
    product_name: '',
    description: '',
    target_audience: '',
    tone_hints: '',
    launch_window: defaultLaunchWindow(),
    video_duration: 15,
    regions: ['IN', 'US'],
  });
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // A selected image uploads to a reference token. A pasted URL takes priority.
  const [refId, setRefId] = useState('');
  const [refUrl, setRefUrl] = useState('');
  const [refPreview, setRefPreview] = useState<string | null>(null);
  const [refFileName, setRefFileName] = useState('');
  const [refUploading, setRefUploading] = useState(false);
  const [refError, setRefError] = useState<string | null>(null);
  const refInputRef = useRef<HTMLInputElement>(null);
  const uploadRequest = useRef(0);

  useEffect(() => {
    if (refPreview) return () => URL.revokeObjectURL(refPreview);
  }, [refPreview]);

  useEffect(() => () => { uploadRequest.current++; }, []);

  const onRefFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.size > 5 * 1024 * 1024) {
      setRefError('Choose an image 5 MB or smaller.');
      e.target.value = '';
      return;
    }
    const request = ++uploadRequest.current;
    setRefId('');
    setRefError(null);
    setRefFileName(f.name);
    setRefPreview(URL.createObjectURL(f));
    setRefUploading(true);
    try {
      const { ref_id } = await api.uploadReference(f);
      if (request === uploadRequest.current) setRefId(ref_id);
    } catch (err) {
      if (request === uploadRequest.current) {
        setRefError(err instanceof Error ? err.message : 'Upload failed');
      }
    } finally {
      if (request === uploadRequest.current) setRefUploading(false);
    }
  };

  const clearRefFile = () => {
    uploadRequest.current++;
    setRefUploading(false);
    setRefId('');
    setRefFileName('');
    setRefPreview(null);
    setRefError(null);
    if (refInputRef.current) refInputRef.current.value = '';
  };

  const set = (k: keyof Brief) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
  ) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const [templateId, setTemplateId] = useState('');
  const applyTemplate = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const t = TEMPLATES.find((x) => x.id === e.target.value);
    if (t) {
      // Templates fill the copy fields; the video duration picker is the
      // user's own choice and survives template application.
      setForm((f) => ({ ...t.brief, video_duration: f.video_duration }));
      setFormError(null);
    }
    setTemplateId(''); // reset — the dropdown is a fill action, not state
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || refUploading) return;
    setFormError(null);
    if (!form.product_name.trim() || !form.description.trim()) {
      setFormError('Product name and description are required.');
      e.currentTarget.querySelector<HTMLElement>(
        form.product_name.trim() ? '#description' : '#product_name',
      )?.focus();
      return;
    }
    setSubmitting(true);
    try {
      const { run_id } = await api.createCampaign({
        ...form,
        product_name: form.product_name.trim(),
        description: form.description.trim(),
        reference_image_ref: refId,
        reference_image_url: refUrl.trim(),
      });
      watchRun(run_id, form.product_name.trim() || 'Campaign');
      navigate(`/run/${run_id}/admin`);
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : 'Failed to start campaign',
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card className="p-4 sm:p-6">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="product_name" className={labelClass}>Product name<RequiredMark /></label>
            <input id="product_name" className={inputClass} maxLength={200}
              placeholder="e.g. VedaGlow Face Oil" value={form.product_name}
              onChange={set('product_name')} required autoComplete="off" />
          </div>
          <div>
            <label htmlFor="brief_template" className={labelClass}>Sample brief</label>
            <select id="brief_template" className={cx(inputClass, 'cursor-pointer')} value={templateId} onChange={applyTemplate}>
              <option value="">Choose a sample to fill the form</option>
              {TEMPLATES.map((template) => <option key={template.id} value={template.id}>{template.label}</option>)}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="description" className={labelClass}>Description<RequiredMark /></label>
          <textarea id="description" rows={3} maxLength={5000} className={cx(inputClass, 'block resize-y')}
            placeholder="What are you launching, and what makes it different?"
            value={form.description} onChange={set('description')} required />
        </div>

        <div className="grid items-start gap-2 sm:grid-cols-2">
          <details className={disclosureClass}>
            <summary className={summaryClass}>
              <ChevronRightIcon className="h-4 w-4 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
              Campaign options
              <span className="ml-auto whitespace-nowrap text-xs font-normal text-zinc-500 dark:text-zinc-400">{form.video_duration}s video</span>
            </summary>
            <div className="space-y-3 border-t border-zinc-200 px-3 py-3 dark:border-zinc-800">
              <div className="grid gap-3 min-[460px]:grid-cols-2">
                <div>
                  <label htmlFor="launch_window" className={labelClass}>Launch date</label>
                  <input id="launch_window" type="date" className={inputClass} value={form.launch_window}
                    onChange={set('launch_window')} min={new Date().toISOString().slice(0, 10)} />
                </div>
                <div>
                  <label htmlFor="video_duration" className={labelClass}>Video length</label>
                  <select id="video_duration" className={inputClass} value={form.video_duration}
                    onChange={(event) => setForm((current) => ({ ...current, video_duration: Number(event.target.value) }))}>
                    <option value={5}>5 seconds</option>
                    <option value={10}>10 seconds</option>
                    <option value={15}>15 seconds</option>
                  </select>
                </div>
              </div>
              <div>
                <span className={labelClass}>Target markets</span>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {[
                    { code: 'IN', name: 'India' },
                    { code: 'US', name: 'United States' },
                    { code: 'UK', name: 'United Kingdom' },
                    { code: 'EU', name: 'Europe' },
                    { code: 'MEA', name: 'Middle East & Africa' },
                    { code: 'APAC', name: 'APAC' },
                  ].map((r) => {
                    const selected = (form.regions ?? ['IN', 'US']).includes(r.code);
                    return (
                      <button
                        key={r.code}
                        type="button"
                        onClick={() =>
                          setForm((current) => {
                            const cur = current.regions ?? ['IN', 'US'];
                            if (selected && cur.length <= 1) return current;
                            return {
                              ...current,
                              regions: selected ? cur.filter((x) => x !== r.code) : [...cur, r.code],
                            };
                          })
                        }
                        className={`rounded-full border px-2.5 py-1 text-xs font-medium transition-colors ${
                          selected
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-800 dark:text-emerald-300'
                            : 'border-zinc-200 text-zinc-600 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-400 dark:hover:bg-zinc-800'
                        }`}
                      >
                        {r.code} · {r.name}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div>
                <label htmlFor="target_audience" className={labelClass}>Target audience</label>
                <input id="target_audience" className={inputClass} maxLength={1000} placeholder="e.g. Urban professionals"
                  value={form.target_audience} onChange={set('target_audience')} autoComplete="off" />
              </div>
              <div>
                <label htmlFor="tone_hints" className={labelClass}>Tone hints</label>
                <input id="tone_hints" className={inputClass} maxLength={1000} placeholder="e.g. Warm and straightforward"
                  value={form.tone_hints} onChange={set('tone_hints')} autoComplete="off" />
              </div>
            </div>
          </details>

          <details className={disclosureClass}>
            <summary className={summaryClass}>
              <ChevronRightIcon className="h-4 w-4 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none" />
              Product image
              <span className="ml-auto whitespace-nowrap text-xs font-normal text-zinc-500 dark:text-zinc-400">
                {refUploading ? 'Uploading…' : refError ? 'Check upload' : refUrl.trim() || refId ? 'Added' : 'Optional'}
              </span>
            </summary>
            <div className="space-y-3 border-t border-zinc-200 px-3 py-3 dark:border-zinc-800">
              <div className="flex items-start gap-3">
                {refPreview && (
                  <img src={refPreview} alt="Product image preview" className="h-12 w-12 shrink-0 rounded-md border border-zinc-200 object-cover dark:border-zinc-800" />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Button type="button" size="sm" variant="secondary" loading={refUploading} onClick={() => refInputRef.current?.click()}>
                      {refFileName ? 'Replace image' : 'Upload image'}
                    </Button>
                    {refFileName && <Button type="button" size="sm" variant="ghost" onClick={clearRefFile}>Remove image</Button>}
                  </div>
                  <input ref={refInputRef} id="reference_file" type="file" aria-label="Upload product image"
                    accept="image/jpeg,image/png,image/webp" className="hidden" onChange={onRefFile} />
                  <p role="status" className="mt-1 truncate text-xs text-zinc-600 dark:text-zinc-400">
                    {refFileName || 'JPEG, PNG, or WebP · up to 5 MB'}
                  </p>
                  {refError && <p role="alert" className="mt-1 text-xs text-rose-700 dark:text-rose-300">{refError} You can launch without an upload.</p>}
                </div>
              </div>
              <div>
                <label htmlFor="reference_url" className={labelClass}>Or use an image URL</label>
                <input id="reference_url" type="url" inputMode="url" className={inputClass} maxLength={2000}
                  placeholder="https://example.com/product.jpg" value={refUrl}
                  onChange={(event) => setRefUrl(event.target.value)} autoComplete="off" />
                {refUrl.trim() && refId && (
                  <p className="mt-1 text-xs text-zinc-600 dark:text-zinc-400">The campaign will use the image URL.</p>
                )}
              </div>
            </div>
          </details>
        </div>

        {formError && (
          <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-800 dark:text-rose-300">
            {formError}
          </p>
        )}

        <div className="flex justify-end border-t border-zinc-200 pt-3 dark:border-zinc-800">
          <Button type="submit" loading={submitting} disabled={refUploading} className="w-full sm:w-auto">
            Generate campaign
            <ArrowRightIcon className="h-4 w-4" />
          </Button>
        </div>
      </form>
    </Card>
  );
}

