import SectionHeader from './SectionHeader';
import { Card } from '../ui';
import { CheckIcon } from '../ui/icons';
import { cx } from '../../lib/cx';

const RUBRIC = [
  { name: 'Tone compliance', weight: 30, note: 'reads like the brand, never like an ad' },
  { name: 'Claim accuracy', weight: 25, note: 'no cures, no fairness promises, no fear' },
  { name: 'CTA presence', weight: 15, note: 'every asset earns its next step' },
  { name: 'Platform fit', weight: 15, note: 'native to the channel, not resized' },
  { name: 'Voice alignment', weight: 15, note: 'uses the brand vocabulary' },
];

const STEPS = [
  {
    n: '01',
    title: 'Score',
    body: 'The critic grades every asset against a 5-dimension rubric — tone, claims, CTA, platform fit, voice. It only ever sees the brand constitution and the drafts. Nothing else.',
  },
  {
    n: '02',
    title: 'Reject or revise',
    body: 'Below 75, the asset goes back with the offending lines quoted and exact fix guidance. The origin agent rewrites with the full brief, brand, and critique in view.',
  },
  {
    n: '03',
    title: 'Approve or escalate',
    body: '75 and above ships. Two failed attempts and the asset is escalated to a human with the full paper trail — never silently dropped, never force-approved.',
  },
];

export default function CriticSection() {
  return (
    <section id="critic" className="scroll-mt-20">
      <SectionHeader
        kicker="The critic loop"
        title="A judge that rejects weak work. In the open."
        sub="Most AI pipelines quietly ship whatever the model produced. Ours scores every asset, quotes the exact lines that fail, and sends them back. Rejections are first-class events you can watch live."
      />

      <div className="mt-12 grid gap-3 lg:grid-cols-3">
        {STEPS.map((s) => (
          <Card key={s.n} className="p-6">
            <div className="font-mono text-xs text-emerald-800 dark:text-sage-300">{s.n}</div>
            <h3 className="mt-2 text-lg font-semibold text-zinc-900 dark:text-zinc-100">{s.title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">{s.body}</p>
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {/* The rubric */}
        <Card className="p-6 sm:p-8">
          <h3 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
            The rubric — five dimensions, fixed weights
          </h3>
          <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-500">
            Score ≥ 75 ships. Everything below goes back for a rewrite.
          </p>
          <div className="mt-6 space-y-4">
            {RUBRIC.map((r) => (
              <div key={r.name}>
                <div className="flex items-baseline justify-between gap-3">
                  <span className="text-sm font-medium text-zinc-800 dark:text-zinc-200">{r.name}</span>
                  <span className="font-mono text-xs tabular-nums text-zinc-600 dark:text-zinc-500">
                    {r.weight}%
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-zinc-100 dark:bg-white/[0.06]">
                  <div
                    className="h-full rounded-full bg-sage-400/70"
                    style={{ width: `${r.weight * 2.4}%` }}
                    aria-hidden="true"
                  />
                </div>
                <p className="mt-1 text-xs text-zinc-600">{r.note}</p>
              </div>
            ))}
          </div>
        </Card>

        {/* Anatomy of a rejection */}
        <Card className="p-6 sm:p-8">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
              Anatomy of a rejection
            </h3>
            <span className="rounded-full bg-amber-400/15 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
              revise · 61.9
            </span>
          </div>
          <p className="mt-1 font-mono text-xs text-zinc-600 dark:text-zinc-500">
            whatsapp_notification · v1
          </p>
          <div className="mt-5 rounded-xl border border-amber-300/20 bg-amber-300/[0.04] p-4">
            <p className="font-mono text-[11px] uppercase tracking-wider text-amber-900 dark:text-amber-200/70">
              Offending line
            </p>
            <p className="mt-1.5 text-sm italic leading-relaxed text-zinc-800 dark:text-zinc-200">
              “Erase 10 years in 7 days!! 50% OFF — hurry, stock running out!!”
            </p>
          </div>
          <div className="mt-4 space-y-2.5 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
            <p>
              <span className="font-medium text-zinc-800 dark:text-zinc-200">Taboos hit:</span>{' '}
              anti-aging promises, discount bait. The heuristic scorer caught
              them with regex; in live mode an LLM applies the same rubric.
            </p>
            <p>
              <span className="font-medium text-zinc-800 dark:text-zinc-200">Fix guidance:</span>{' '}
              “Rewrite in the brand voice: warm, ritual-led, zero urgency.”
              The copywriter gets this, the prior draft, and the brand
              constitution — then tries again.
            </p>
          </div>
          <div className="mt-5 flex items-center gap-2 border-t border-zinc-200 dark:border-white/[0.06] pt-4 text-xs text-zinc-600 dark:text-zinc-500">
            <CheckIcon className="h-4 w-4 shrink-0 text-emerald-700 dark:text-sage-400" />
            Every verdict — approve, revise, escalate — streams to the event log
            with the score attached.
          </div>
        </Card>
      </div>

      <p className={cx('mt-8 max-w-2xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-500')}>
        The critic is the brand's immune system: discount-bait, cure claims,
        fairness promises, fear language, chemophobia — detected and rejected
        before a single asset reaches a customer.
      </p>
    </section>
  );
}
