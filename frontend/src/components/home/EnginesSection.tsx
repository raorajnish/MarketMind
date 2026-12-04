import SectionHeader from './SectionHeader';
import { Card } from '../ui';
import { CalendarIcon, ChartIcon, CheckIcon } from '../ui/icons';

const PROOFS = [
  'AST import-guard test (test_no_llm_imports.py) fails the build if either engine imports an LLM or HTTP client',
  'Dependencies: stdlib + networkx / numpy / pandas. Nothing else.',
  'Same brief, same outputs — byte-identical, every run. Fully auditable.',
];

export default function EnginesSection() {
  return (
    <section id="engines" className="scroll-mt-20">
      <SectionHeader
        kicker="Deterministic engines"
        title="The math layer runs zero LLM."
        sub="Two engines do the quantitative work — keyword influence and publishing timing — with pure algorithms. No prompts, no temperature, no hallucinations. The same brief produces byte-identical output, every run."
      />

      <div className="mt-12 grid gap-6 lg:grid-cols-2">
        <Card className="p-6 sm:p-8">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-400/10 text-slate-700 dark:text-slate-300">
            <ChartIcon className="h-5 w-5" />
          </div>
          <div className="mt-4 flex items-center gap-2">
            <h3 className="font-mono text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              keyword_graph_engine
            </h3>
            <span
              title="Zero LLM — deterministic engine"
              className="rounded-full border border-zinc-200 dark:border-white/10 px-1.5 font-mono text-[10px] leading-tight text-zinc-600 dark:text-zinc-500"
            >
              ∅
            </span>
          </div>
          <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
            Builds a term co-occurrence network from the brief and ranks it with{' '}
            <span className="text-zinc-800 dark:text-zinc-200">PageRank</span> — the algorithm
            behind Google. The top 20 terms by influence become the SEO spine
            every article is written against.
          </p>
          <div className="mt-5 flex flex-wrap gap-2 font-mono text-[11px]">
            {['co-occurrence graph', 'networkx.pagerank', 'top-20 spine'].map((t) => (
              <span
                key={t}
                className="rounded-full border border-zinc-200 dark:border-white/[0.08] bg-zinc-50 dark:bg-white/[0.03] px-2.5 py-1 text-zinc-600 dark:text-zinc-400"
              >
                {t}
              </span>
            ))}
          </div>
        </Card>

        <Card className="p-6 sm:p-8">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-400/10 text-slate-700 dark:text-slate-300">
            <CalendarIcon className="h-5 w-5" />
          </div>
          <div className="mt-4 flex items-center gap-2">
            <h3 className="font-mono text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              timing_optimizer
            </h3>
            <span
              title="Zero LLM — deterministic engine"
              className="rounded-full border border-zinc-200 dark:border-white/10 px-1.5 font-mono text-[10px] leading-tight text-zinc-600 dark:text-zinc-500"
            >
              ∅
            </span>
          </div>
          <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
            Produces a <span className="text-zinc-800 dark:text-zinc-200">30-day publishing grid</span>:
            every day × platform × daypart slot is scored from platform
            weights, weekday and region multipliers, and festival boosts —
            then assets are greedily assigned to their highest-weight free slot.
          </p>
          <div className="mt-5 grid grid-cols-2 gap-2 font-mono text-[11px]">
            {[
              ['IN · Diwali', '×1.50 boost'],
              ['IN · WhatsApp', '×1.30 affinity'],
              ['US · Black Friday', '×1.50 boost'],
              ['US · LinkedIn', '×1.15 affinity'],
            ].map(([k, v]) => (
              <div
                key={k}
                className="flex items-center justify-between rounded-lg border border-zinc-200 dark:border-white/[0.08] bg-zinc-50 dark:bg-white/[0.03] px-2.5 py-1.5"
              >
                <span className="text-zinc-600 dark:text-zinc-400">{k}</span>
                <span className="tabular-nums text-emerald-800 dark:text-sage-300">{v}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-6 rounded-2xl border border-sage-400/20 bg-sage-400/[0.04] p-6 sm:p-8">
        <h3 className="text-sm font-semibold uppercase tracking-wider text-emerald-800 dark:text-sage-300">
          Proven, not promised
        </h3>
        <ul className="mt-4 space-y-2.5">
          {PROOFS.map((p) => (
            <li key={p} className="flex items-start gap-2.5 text-sm text-zinc-700 dark:text-zinc-300">
              <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700 dark:text-sage-400" />
              {p}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
