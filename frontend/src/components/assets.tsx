import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Asset, TimingRow } from '../api/types';
import { apiBase } from '../api/client';
import { Badge, Card } from './ui';
import {
  ChatIcon,
  CheckIcon,
  DocIcon,
  FilmIcon,
  MegaphoneIcon,
  SparkIcon,
} from './ui/icons';
import { cx } from '../lib/cx';

/** Shared asset presentation components (gallery cards, modal, full-content
 *  renderers). Extracted from the client view so the shareable client link
 *  page can reuse the exact same visuals. */

/* ---------- defensive content helpers (backend content is `any`) ---------- */

export function textOf(v: unknown): string {
  if (typeof v === 'string') return v;
  if (v == null) return '';
  if (typeof v === 'object') {
    const o = v as Record<string, unknown>;
    for (const k of ['text', 'copy', 'body', 'content', 'message', 'post']) {
      if (typeof o[k] === 'string') return o[k] as string;
    }
  }
  return '';
}

export function arrOf(v: unknown): unknown[] {
  return Array.isArray(v) ? v : [];
}

export function objOf(v: unknown): Record<string, unknown> {
  return v !== null && typeof v === 'object' && !Array.isArray(v)
    ? (v as Record<string, unknown>)
    : {};
}

export const lower = (a: Asset) => a.type.toLowerCase();
export const isImage = (a: Asset) => lower(a).includes('image');
export const isVideo = (a: Asset) => lower(a).includes('video');
export const isWhatsApp = (a: Asset) => lower(a).includes('whatsapp');
export const isSocial = (a: Asset) =>
  /instagram|linkedin|social|post|tweet/.test(lower(a)) && !isWhatsApp(a);
export const isBlog = (a: Asset) =>
  lower(a).includes('blog') || lower(a).includes('article');
export const isTone = (a: Asset) =>
  lower(a).includes('tone') ||
  lower(a).includes('guideline') ||
  lower(a).includes('voice');
export const isSummary = (a: Asset) => lower(a).includes('summary');

export const platformBadge: Record<string, 'accent' | 'info' | 'success' | 'warning' | 'neutral'> = {
  instagram: 'accent',
  linkedin: 'info',
  whatsapp: 'success',
  blog: 'warning',
  seo: 'warning',
  email: 'neutral',
  sms: 'neutral',
};

export function platformOf(row: TimingRow): string {
  return row.platform.toLowerCase();
}

export type AssetKind = 'image' | 'video' | 'social' | 'whatsapp' | 'blog' | 'tone' | 'other';

export function assetKind(a: Asset): AssetKind {
  if (isImage(a)) return 'image';
  if (isVideo(a)) return 'video';
  if (isWhatsApp(a)) return 'whatsapp';
  if (isSocial(a)) return 'social';
  if (isBlog(a)) return 'blog';
  if (isTone(a)) return 'tone';
  return 'other';
}

export const KIND_META: Record<AssetKind, { label: string; badge: 'accent' | 'info' | 'success' | 'warning' | 'neutral' }> = {
  image: { label: 'Visual', badge: 'accent' },
  video: { label: 'Video', badge: 'accent' },
  social: { label: 'Social', badge: 'info' },
  whatsapp: { label: 'WhatsApp', badge: 'success' },
  blog: { label: 'Blog', badge: 'warning' },
  tone: { label: 'Tone', badge: 'neutral' },
  other: { label: 'Asset', badge: 'neutral' },
};

export function KindIcon({ kind, className }: { kind: AssetKind; className?: string }) {
  switch (kind) {
    case 'image':
      return <SparkIcon className={className} />;
    case 'video':
      return <FilmIcon className={className} />;
    case 'social':
      return <MegaphoneIcon className={className} />;
    case 'whatsapp':
      return <ChatIcon className={className} />;
    case 'blog':
      return <DocIcon className={className} />;
    case 'tone':
      return <CheckIcon className={className} />;
    default:
      return <DocIcon className={className} />;
  }
}

/** Short display title for a gallery card. */
export function assetTitle(a: Asset): string {
  const o = objOf(a.content);
  const list = arrOf(a.content);
  const kind = assetKind(a);
  if (kind === 'image') {
    if (typeof o.title === 'string' && o.title) return o.title;
    return 'Campaign visual';
  }
  if (kind === 'video') {
    const first = objOf(list[0] ?? o);
    if (typeof first.title === 'string' && first.title) return first.title;
    return 'Video concept';
  }
  if (kind === 'blog') {
    if (typeof o.title === 'string' && o.title) return o.title;
    return 'SEO article';
  }
  if (kind === 'social') {
    const t = lower(a);
    const platform = t.includes('instagram')
      ? 'Instagram'
      : t.includes('linkedin')
        ? 'LinkedIn'
        : 'Social';
    return `${platform} post`;
  }
  if (kind === 'whatsapp') return 'WhatsApp notification';
  if (kind === 'tone') return 'Tone of voice';
  return a.type.replace(/_/g, ' ');
}

/** One-line preview for a gallery card. */
export function assetPreview(a: Asset): string {
  const o = objOf(a.content);
  const list = arrOf(a.content);
  const kind = assetKind(a);
  if (kind === 'image') {
    const p = typeof o.prompt === 'string' ? o.prompt : '';
    return p.length > 140 ? p.slice(0, 139) + '…' : p;
  }
  if (kind === 'video') {
    const first = objOf(list[0] ?? o);
    if (typeof first.logline === 'string' && first.logline) return first.logline;
    if (typeof o.note === 'string' && o.note) return o.note;
    if (typeof o.prompt === 'string' && o.prompt) return o.prompt;
    return '';
  }
  if (kind === 'blog') {
    const body = String(o.body ?? textOf(a.content));
    return body.split(/\n\s*\n/)[0] ?? '';
  }
  return textOf(a.content);
}

export function statusVariant(status: string | undefined): 'success' | 'warning' | 'danger' | 'neutral' {
  const s = (status ?? '').toLowerCase();
  if (s === 'approved') return 'success';
  if (s === 'rejected') return 'danger';
  if (s === 'escalated') return 'warning';
  return 'neutral';
}

/* ---------- asset gallery ---------- */

/** Rendered-image URL for a visual asset (set by the backend), else ''. */
export function imageUrl(a: Asset): string {
  const u = objOf(a.content).url;
  if (typeof u !== 'string') return '';
  return u.startsWith('/api/') ? `${apiBase}${u}` : u;
}

function VisualCard({ asset, full }: { asset: Asset; full?: boolean }) {
  const o = objOf(asset.content);
  const url = imageUrl(asset);
  const mode = typeof o.image_mode === 'string' ? o.image_mode : 'demo';
  return (
    <Card className={full ? 'overflow-hidden p-0' : 'p-4'}>
      {url ? (
        <img
          src={url}
          alt={assetTitle(asset)}
          loading="lazy"
          className={full ? 'w-full object-contain' : 'aspect-[4/3] w-full rounded-xl object-cover'}
        />
      ) : (
        <div className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-2 rounded-xl bg-zinc-100 dark:bg-zinc-800 p-4 text-center">
          <SparkIcon className="h-6 w-6 text-zinc-400" />
          <p className="text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
            {typeof o.note === 'string' && o.note
              ? o.note
              : 'Render pending — add a Hugging Face or Agnes AI key to generate this visual.'}
          </p>
        </div>
      )}
      <div className={full ? 'p-6' : 'pt-3'}>
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">{assetTitle(asset)}</span>
          <span className="ml-auto rounded-full border border-zinc-200 dark:border-zinc-800 px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
            {mode}
          </span>
        </div>
        {typeof o.prompt === 'string' && o.prompt && (
          <p className={cx('mt-2 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400', !full && 'line-clamp-3')}>
            {o.prompt}
          </p>
        )}
        {typeof o.model === 'string' && o.model && (
          <p className="mt-2 font-mono text-[10px] text-zinc-400">{o.model}</p>
        )}
      </div>
    </Card>
  );
}

export function socialCreative(asset: Asset, assets: Asset[]) {
  if (!['instagram_post', 'linkedin_post'].includes(asset.type)) return undefined;
  const status = (asset.status ?? '').toLowerCase();
  if (status !== 'approved' && status !== 'escalated') return undefined;
  const source = asset.source_asset_id ?? asset.id;
  const fallbackImageId = asset.type === 'instagram_post' ? 'visual_hero' : 'visual_banner';
  return assets.find((image) =>
    assetKind(image) === 'image' && imageUrl(image) &&
    (!image.region || image.region === asset.region) &&
    (image.source_asset_id === source || image.source_asset_id === asset.id ||
      (!image.source_asset_id && image.id === fallbackImageId)),
  );
}

export function AssetGalleryCard({
  asset,
  creative,
  onOpen,
}: {
  asset: Asset;
  creative?: Asset;
  onOpen: (a: Asset) => void;
}) {
  const kind = assetKind(asset);
  const meta = KIND_META[kind];
  const preview = assetPreview(asset);
  if (kind === 'image') {
    return (
      <button
        type="button"
        onClick={() => onOpen(asset)}
        aria-label={`Open ${assetTitle(asset)}`}
        className="group block w-full rounded-2xl text-left transition-all hover:-translate-y-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
      >
        <VisualCard asset={asset} />
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={() => onOpen(asset)}
      aria-label={`Open ${assetTitle(asset)}`}
      className="group flex flex-col rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-4 text-left shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
    >
      <div className="flex items-start justify-between gap-2">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600/10 text-indigo-600 dark:text-indigo-300 transition-colors group-hover:bg-indigo-600/15">
          <KindIcon kind={kind} className="h-5 w-5" />
        </span>
        {asset.region && (
          <Badge variant="neutral">
            {asset.region}
          </Badge>
        )}
      </div>
      {creative && (
        <img src={imageUrl(creative)} alt="" loading="lazy" className="mt-3 aspect-video w-full rounded-xl object-cover" />
      )}
      {!creative && kind === 'video' && imageUrl(asset) && (
        <video
          src={imageUrl(asset)}
          muted
          playsInline
          preload="metadata"
          className="mt-3 aspect-video w-full rounded-xl bg-zinc-950 object-cover"
        />
      )}
      <div className="mt-3 line-clamp-2 min-h-[2.5rem] text-sm font-semibold leading-snug text-zinc-900 dark:text-zinc-100">
        {assetTitle(asset)}
      </div>
      {preview && (
        <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
          {preview}
        </p>
      )}
      <div className="mt-3 flex items-center gap-2 border-t border-zinc-100 dark:border-zinc-800 pt-2.5">
        <Badge variant={meta.badge}>
          {meta.label}
        </Badge>
        <span className="text-[11px] text-zinc-400">v{asset.version}</span>
        <span className="ml-auto">
          <Badge variant={statusVariant(asset.status)}>
            {asset.status || 'draft'}
          </Badge>
        </span>
      </div>
    </button>
  );
}

/** Full-content renderer reused inside the gallery modal. */
export function AssetFullView({ asset, creative }: { asset: Asset; creative?: Asset }) {
  const kind = assetKind(asset);
  if (kind === 'image') return <VisualCard asset={asset} full />;
  if (kind === 'video') {
    const url = imageUrl(asset);
    if (url) {
      return (
        <video
          aria-label={assetTitle(asset)}
          className="aspect-video w-full rounded-xl bg-zinc-950"
          src={url}
          controls
          playsInline
          preload="metadata"
        />
      );
    }
    const o = objOf(asset.content);
    if (['video_scene', 'video_plan', 'video_final'].includes(asset.type)) {
      const scenes = arrOf(o.scenes).map(objOf);
      return (
        <Card className="space-y-4 p-6">
          {typeof o.note === 'string' && o.note && (
            <div className="rounded-xl border border-amber-200 dark:border-amber-400/30 bg-amber-50 dark:bg-amber-950/40 p-3.5 text-sm text-amber-900 dark:text-amber-200">
              {o.note}
            </div>
          )}
          {typeof o.prompt === 'string' && o.prompt && (
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">Scene prompt</div>
              <p className="mt-1.5 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">{o.prompt}</p>
            </div>
          )}
          {scenes.length > 0 && (
            <div className="space-y-2.5">
              <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">Planned scenes</div>
              {scenes.map((sc, idx) => (
                <div key={idx} className="rounded-xl border border-zinc-200 dark:border-zinc-800 p-3 text-sm text-zinc-700 dark:text-zinc-300">
                  <div className="font-semibold text-zinc-900 dark:text-zinc-100">
                    Scene {String(sc.scene ?? idx + 1)} — {String(sc.beat ?? '')}
                  </div>
                  {typeof sc.prompt === 'string' && <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">{sc.prompt}</p>}
                </div>
              ))}
            </div>
          )}
        </Card>
      );
    }
    return <VideoConceptCard asset={asset} />;
  }
  if (kind === 'social') return <SocialPostCard asset={asset} creative={creative} />;
  if (kind === 'whatsapp') return <WhatsAppPreview asset={asset} />;
  if (kind === 'blog') return <BlogCard asset={asset} />;
  if (kind === 'tone') return <ToneCard asset={asset} fallback="" />;
  return (
    <Card className="p-6">
      <p className="whitespace-pre-wrap text-sm text-zinc-700 dark:text-zinc-300">
        {textOf(asset.content) || JSON.stringify(asset.content, null, 2)}
      </p>
    </Card>
  );
}

export function AssetModal({
  asset,
  creative,
  onClose,
  onApprove,
}: {
  asset: Asset;
  creative?: Asset;
  onClose: () => void;
  onApprove?: (assetId: string) => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [onClose]);

  const kind = assetKind(asset);
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label={assetTitle(asset)}
    >
      <button
        type="button"
        aria-label="Close"
        onClick={onClose}
        className="absolute inset-0 cursor-default bg-zinc-950/50 backdrop-blur-sm"
      />
      <div className="relative max-h-[88vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-zinc-50 dark:bg-zinc-950 p-4 shadow-2xl sm:p-6">
        <div className="mb-4 flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600/10 text-indigo-600 dark:text-indigo-300">
            <KindIcon kind={kind} className="h-4 w-4" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-base font-semibold text-zinc-900 dark:text-zinc-100">
              {assetTitle(asset)}
            </div>
            <div className="flex items-center gap-2 text-xs text-zinc-500 dark:text-zinc-400">
              <span>v{asset.version}</span>
              {asset.region && <span>· {asset.region}</span>}
              <Badge variant={statusVariant(asset.status)}>
                {asset.status || 'draft'}
              </Badge>
              {onApprove && asset.status !== 'approved' && (
                <button
                  type="button"
                  onClick={() => onApprove(asset.id)}
                  className="rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 transition-colors hover:bg-emerald-500/20 dark:text-emerald-300"
                >
                  Approve asset
                </button>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-zinc-500 dark:text-zinc-400 transition-colors hover:bg-zinc-200/70 dark:hover:bg-zinc-800 hover:text-zinc-800 dark:hover:text-zinc-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <span aria-hidden className="text-lg leading-none">×</span>
          </button>
        </div>
        <AssetFullView asset={asset} creative={creative} />
      </div>
    </div>
  );
}

/* ---------- small building blocks ---------- */

export function Section({
  icon,
  title,
  hint,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-10">
      <div className="mb-4 flex items-center gap-2.5">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600/10 text-indigo-600 dark:text-indigo-300">
          {icon}
        </span>
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
            {title}
          </h2>
          {hint && <p className="text-xs text-zinc-500 dark:text-zinc-400">{hint}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

export function VideoConceptCard({ asset }: { asset: Asset }) {
  const raw = objOf(asset.content);
  const list = arrOf(asset.content);
  const concepts: Record<string, unknown>[] = (
    list.length > 0 ? list : [asset.content]
  ).map(objOf);

  return (
    <Card className="overflow-hidden p-0">
      <div className="border-b border-zinc-100 dark:border-zinc-800 bg-zinc-50/60 dark:bg-zinc-950/60 px-5 py-3">
        <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
          {asset.type.replace(/_/g, ' ')} · v{asset.version}
        </div>
      </div>
      <div className="space-y-6 p-5">
        {concepts.map((c, i) => (
          <div key={i} className={cx(i > 0 && 'border-t border-zinc-100 dark:border-zinc-800 pt-6')}>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
                {String(c.title ?? `Concept ${i + 1}`)}
              </h3>
              {!!c.mood && (
                <Badge variant="accent">
                  {String(c.mood)}
                </Badge>
              )}
            </div>
            {!!c.logline && (
              <p className="mt-1.5 text-sm italic leading-relaxed text-zinc-600 dark:text-zinc-400">
                “{String(c.logline)}”
              </p>
            )}
            {arrOf(c.shots).length > 0 && (
              <div className="mt-3">
                <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Shot list
                </div>
                <ol className="mt-1.5 space-y-1.5">
                  {arrOf(c.shots).map((s, j) => (
                    <li key={j} className="flex gap-2.5 text-sm text-zinc-700 dark:text-zinc-300">
                      <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-zinc-100 dark:bg-zinc-800 font-mono text-[10px] text-zinc-500 dark:text-zinc-400">
                        {j + 1}
                      </span>
                      {String(s)}
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {arrOf(c.vo_beats).length > 0 && (
              <div className="mt-3 rounded-lg bg-zinc-50 dark:bg-zinc-950 p-3.5">
                <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                  Voice-over beats
                </div>
                <ul className="mt-1.5 space-y-1 text-sm text-zinc-700 dark:text-zinc-300">
                  {arrOf(c.vo_beats).map((b, j) => (
                    <li key={j}>· {String(b)}</li>
                  ))}
                </ul>
              </div>
            )}
            {concepts.length === 1 && !c.title && (
              <p className="text-sm text-zinc-700 dark:text-zinc-300">{textOf(raw)}</p>
            )}
          </div>
        ))}
      </div>
    </Card>
  );
}

export function SocialPostCard({ asset, creative }: { asset: Asset; creative?: Asset }) {
  const platform = asset.type.toLowerCase().includes('instagram')
    ? 'instagram'
    : asset.type.toLowerCase().includes('linkedin')
      ? 'linkedin'
      : 'social';
  return (
    <Card className="p-5">
      <div className="flex items-center justify-between">
        <Badge variant={platformBadge[platform] ?? 'neutral'}>
          {platform}
        </Badge>
        <span className="text-xs text-zinc-400">v{asset.version}</span>
      </div>
      {creative && (
        <img src={imageUrl(creative)} alt={assetTitle(creative)} className="mt-4 max-h-[520px] w-full rounded-xl bg-zinc-100 object-contain dark:bg-zinc-950" />
      )}
      {!creative && asset.status === 'approved' && platform !== 'social' && (
        <p className="mt-3 text-xs text-zinc-500 dark:text-zinc-400">No rendered image available.</p>
      )}
      <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
        {textOf(asset.content) || '—'}
      </p>
    </Card>
  );
}

export function WhatsAppPreview({ asset }: { asset: Asset }) {
  const primary = textOf(asset.content);
  const alternatives = arrOf(objOf(asset.content).messages).filter((message): message is string => typeof message === 'string');
  const messages = [...new Set([primary, ...alternatives].map((message) => message.trim()).filter(Boolean))];
  const [copyStatus, setCopyStatus] = useState<{ index: number; message: string }>();
  async function copy(message: string, index: number) {
    try {
      await navigator.clipboard.writeText(message);
      setCopyStatus({ index, message: 'Copied' });
    } catch {
      setCopyStatus({ index, message: 'Copy failed. Select and copy the message manually.' });
    }
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-zinc-200 dark:border-zinc-800 shadow-sm">
      <p role="status" className="sr-only">{copyStatus?.message}</p>
      <div className="flex items-center gap-3 bg-[#075E54] px-4 py-3 text-white dark:bg-[#1f2c34]">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-400/20 text-emerald-200">
          <ChatIcon className="h-5 w-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold">WhatsApp Business</div>
          <div className="text-[11px] text-emerald-100/80 dark:text-zinc-400">
            {messages.length} {messages.length === 1 ? 'message option' : 'message options'}
          </div>
        </div>
      </div>

      <div className="space-y-3 bg-[#efeae2] p-4 dark:bg-[#0b141a]">
        {messages.length === 0 && (
          <p className="text-sm text-zinc-600 dark:text-zinc-400">No message available.</p>
        )}
        {messages.map((message, index) => (
          <div key={`${index}-${message.slice(0, 24)}`} className="flex justify-end">
            <div className="relative max-w-[92%] min-w-[220px] rounded-2xl rounded-tr-sm bg-[#d9fdd3] px-3.5 py-2.5 text-zinc-900 shadow-sm dark:bg-[#005c4b] dark:text-zinc-100">
              <div className="mb-1.5 flex items-center justify-between gap-3">
                <span className="text-[11px] font-semibold text-emerald-800 dark:text-emerald-200">
                  {messages.length > 1 ? `Option ${index + 1}` : 'Message'} · {message.length} chars
                </span>
                <button
                  type="button"
                  aria-label={'Copy message ' + (index + 1)}
                  onClick={() => void copy(message, index)}
                  className="rounded-md bg-black/5 px-2 py-0.5 text-[11px] font-medium text-zinc-700 transition-colors hover:bg-black/10 dark:bg-white/10 dark:text-zinc-100 dark:hover:bg-white/20"
                >
                  {copyStatus?.index === index && copyStatus.message === 'Copied' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <p className="whitespace-pre-wrap break-words text-sm leading-relaxed">{message}</p>
              <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-zinc-500 dark:text-emerald-100/70">
                <span>Now</span>
                <span className="font-semibold text-sky-600 dark:text-sky-300" aria-hidden>✓✓</span>
              </div>
              {copyStatus?.index === index && copyStatus.message !== 'Copied' && (
                <p className="mt-1.5 text-xs text-rose-700 dark:text-rose-300">{copyStatus.message}</p>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function BlogCard({ asset }: { asset: Asset }) {
  const o = objOf(asset.content);
  const title = String(o.title ?? 'Blog article');
  const body = String(o.body ?? textOf(asset.content)).trim();
  const hasTitle = /^#\s/.test(body);
  function downloadMarkdown() {
    const escapedTitle = title.replace(/[\\`*_{}\[\]()#+!<>]/g, '\\$&').replace(/\s+/g, ' ');
    const markdown = hasTitle ? body : `# ${escapedTitle}\n\n${body}`;
    const url = URL.createObjectURL(new Blob([`${markdown}\n`], { type: 'text/markdown;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `${title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 100) || 'blog-article'}.md`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return (
    <Card className="p-6 sm:p-8">
      <div className="flex flex-wrap items-center justify-between gap-2">
      <Badge variant="warning">
        Blog · SEO optimized
      </Badge>
      <button type="button" onClick={downloadMarkdown} className="rounded-lg border border-zinc-200 px-3 py-1.5 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">
        Download Markdown
      </button>
      </div>
      {!hasTitle && <h3 className="mt-4 text-2xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
        {title}
      </h3>}
      <div className="mt-4 space-y-4 break-words text-[15px] leading-7 text-zinc-700 dark:text-zinc-300 [&_h1]:text-2xl [&_h2]:mt-7 [&_h2]:text-xl [&_h3]:text-lg [&_:is(h1,h2,h3,h4,h5,h6)]:font-semibold [&_a]:underline [&_ul]:list-disc [&_ol]:list-decimal [&_:is(ul,ol)]:pl-6 [&_blockquote]:border-l-2 [&_blockquote]:pl-4 [&_pre]:overflow-auto [&_table]:w-full [&_:is(th,td)]:border [&_:is(th,td)]:p-2">
        <ReactMarkdown skipHtml remarkPlugins={[remarkGfm]} disallowedElements={['img']} components={{
          table: ({ node: _node, ...props }) => <div className="overflow-x-auto"><table {...props} /></div>,
        }}>{body}</ReactMarkdown>
      </div>
    </Card>
  );
}

export function ToneCard({ asset, fallback }: { asset?: Asset; fallback: string }) {
  const o = asset ? objOf(asset.content) : {};
  const dos = arrOf(o.dos ?? o.do).map(String);
  const donts = arrOf(o.donts ?? o.dont ?? o.avoid).map(String);
  const voice = o.voice ? String(o.voice) : '';

  return (
    <Card className="p-6">
      <h3 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
        Tone-of-voice compliance
      </h3>
      {voice && <p className="mt-1.5 text-sm text-zinc-600 dark:text-zinc-400">{voice}</p>}
      {fallback && !voice && (
        <p className="mt-1.5 border-l-2 border-indigo-200 dark:border-indigo-400/30 pl-3 text-sm italic text-zinc-600 dark:text-zinc-400">
          {fallback}
        </p>
      )}
      {(dos.length > 0 || donts.length > 0) && (
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div className="rounded-xl bg-emerald-50/70 dark:bg-emerald-950/45 p-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
              Always
            </div>
            <ul className="mt-2 space-y-1.5">
              {dos.map((d, i) => (
                <li key={i} className="flex gap-2 text-sm text-zinc-700 dark:text-zinc-300">
                  <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-300" />
                  {d}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-xl bg-rose-50/70 dark:bg-rose-950/40 p-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-rose-700 dark:text-rose-300">
              Never
            </div>
            <ul className="mt-2 space-y-1.5">
              {donts.map((d, i) => (
                <li key={i} className="flex gap-2 text-sm text-zinc-700 dark:text-zinc-300">
                  <span className="mt-0.5 font-bold text-rose-500 dark:text-rose-400">×</span>
                  {d}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </Card>
  );
}

