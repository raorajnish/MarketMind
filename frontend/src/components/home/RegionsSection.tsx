import SectionHeader from './SectionHeader';
import { Card } from '../ui';
import { GlobeIcon } from '../ui/icons';

const REGIONS = [
  {
    code: 'IN',
    name: 'India',
    points: [
      'WhatsApp-first publishing (×1.30 platform affinity)',
      'Diwali-season narrative frames — “gift the ritual” gifting angles',
      'Festival boosts: Diwali ×1.50, Dhanteras ×1.30 on the timing grid',
    ],
  },
  {
    code: 'US',
    name: 'United States',
    points: [
      'LinkedIn + blog-led cadence (×1.15 / ×1.10 affinity)',
      'WhatsApp de-emphasized — SMS/email templates instead',
      'Festival boosts: Black Friday ×1.50, Thanksgiving ×1.20',
    ],
  },
];

export default function RegionsSection() {
  return (
    <section id="regions" className="scroll-mt-20">
      <SectionHeader
        kicker="Regions"
        title="Two markets. Two campaigns."
        sub="Localization re-aligns the campaign — cultural moments, platform mix, and framing — not just the language. Every localized asset carries lineage back to its source."
      />

      <div className="mt-12 grid gap-6 lg:grid-cols-2">
        {REGIONS.map((r) => (
          <Card key={r.code} className="p-6 sm:p-8">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sage-400/10 text-emerald-800 dark:text-sage-300">
                  <GlobeIcon className="h-5 w-5" />
                </div>
                <h3 className="text-lg font-semibold text-zinc-900 dark:text-zinc-100">{r.name}</h3>
              </div>
              <span className="rounded-full border border-zinc-200 dark:border-white/10 px-3 py-1 font-mono text-xs text-zinc-600 dark:text-zinc-400">
                {r.code}
              </span>
            </div>
            <ul className="mt-5 space-y-3">
              {r.points.map((p) => (
                <li key={p} className="flex items-start gap-3 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-sage-400/70" />
                  {p}
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </section>
  );
}
