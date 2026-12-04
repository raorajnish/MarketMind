import SectionHeader from './SectionHeader';
import { ArrowRightIcon, RefreshIcon } from '../ui/icons';
import { cx } from '../../lib/cx';

interface Agent {
  name: string;
  role: string;
  det?: boolean;
}

interface Stage {
  label: string;
  note: string;
  agents: Agent[];
}

const STAGES: Stage[] = [
  {
    label: 'Research',
    note: 'parallel from the brief',
    agents: [
      { name: 'market_intel', role: 'Maps the market — competitors, search demand, cultural context — before anyone writes a word.' },
      { name: 'brand_architect', role: 'Distills the brief into a brand constitution: voice, vocabulary, and taboos.' },
    ],
  },
  {
    label: 'Create',
    note: 'three specialists, in parallel',
    agents: [
      { name: 'video_director', role: 'Concepts the hero video: hook, beats, and shot list.' },
      { name: 'social_copywriter', role: 'Writes platform-native social copy for Instagram and LinkedIn.' },
      { name: 'seo_strategist', role: 'Drafts search-led blog articles built on the keyword network.' },
    ],
  },
  {
    label: 'Math',
    note: 'zero LLM — provably pure',
    agents: [
      { name: 'keyword_graph_engine', role: 'Ranks the brief\u2019s term network with PageRank; the top 20 become the SEO spine.', det: true },
      { name: 'timing_optimizer', role: 'Builds the 30-day publishing grid from platform, region, and festival weights.', det: true },
    ],
  },
  {
    label: 'Judge',
    note: 'scores every asset',
    agents: [
      { name: 'critic', role: 'Grades each asset on a 5-dimension rubric and rejects what fails — in the open.' },
    ],
  },
  {
    label: 'Localize',
    note: 'culture, not translation',
    agents: [
      { name: 'localization_specialist', role: 'Re-aligns the campaign for India and the US, with lineage to every source asset.' },
    ],
  },
  {
    label: 'Design',
    note: 'from approved assets',
    agents: [
      { name: 'visual_designer', role: 'Renders campaign visuals with FLUX image generation — hero creative, blog header, banner.' },
    ],
  },
  {
    label: 'Ship',
    note: 'client-ready package',
    agents: [
      { name: 'account_manager', role: 'Packages the approved, localized campaign for sign-off.' },
    ],
  },
];

function FlowArrow() {
  return (
    <div className="flex items-center justify-center" aria-hidden="true">
      <ArrowRightIcon className="h-4 w-4 rotate-90 text-emerald-700 dark:text-sage-400/60 lg:rotate-0" />
    </div>
  );
}

export default function PipelineSection() {
  return (
    <section id="how-it-works" className="scroll-mt-20">
      <SectionHeader
        kicker="How it works"
        title="A pipeline with job titles."
        sub="Nine agents, two deterministic engines, one LangGraph. Strict role segregation — the critic, for instance, only ever sees the brand constitution and the drafts, never the research."
      />

      {/* Pipeline flow */}
      <div className="mt-12 flex flex-col gap-3 lg:flex-row lg:items-stretch lg:gap-1">
        {STAGES.map((stage, i) => (
          <div key={stage.label} className="flex min-w-0 flex-1 flex-col gap-3">
            <div
              className={cx(
                'flex-1 rounded-2xl border p-4',
                stage.label === 'Math'
                  ? 'border-slate-400/20 bg-slate-400/[0.04]'
                  : 'border-zinc-200 dark:border-white/[0.08] bg-zinc-50 dark:bg-white/[0.02]',
              )}
            >
              <div className="flex items-baseline justify-between gap-2">
                <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                  {stage.label}
                </h3>
                <span className="text-right font-mono text-[10px] uppercase tracking-wider text-zinc-600">
                  {stage.note}
                </span>
              </div>
              <div className="mt-3 space-y-2">
                {stage.agents.map((a) => (
                  <div
                    key={a.name}
                    className="flex items-center gap-2 rounded-lg border border-zinc-200 dark:border-white/[0.08] bg-white/90 dark:bg-black/40 px-2.5 py-2"
                  >
                    <span
                      className={cx(
                        'h-1.5 w-1.5 shrink-0 rounded-full',
                        a.det ? 'bg-slate-400/80' : 'bg-sage-400/80',
                      )}
                    />
                    <span className="truncate font-mono text-[11px] text-zinc-700 dark:text-zinc-300">
                      {a.name}
                    </span>
                    {a.det && (
                      <span
                        title="Zero LLM — deterministic engine"
                        className="shrink-0 rounded-full border border-zinc-200 dark:border-white/10 px-1 font-mono text-[8px] leading-tight text-zinc-600 dark:text-zinc-500"
                      >
                        ∅
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
            {i < STAGES.length - 1 && <FlowArrow />}
            {stage.label === 'Judge' && (
              <div className="flex items-center gap-2 rounded-lg border border-dashed border-amber-300/25 bg-amber-300/[0.04] px-2.5 py-2">
                <RefreshIcon className="h-3.5 w-3.5 shrink-0 text-amber-800 dark:text-amber-300/80" />
                <span className="font-mono text-[10px] leading-snug text-amber-900 dark:text-amber-200/70">
                  revise → origin agents → critic, max 2 attempts
                </span>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Agent roster */}
      <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {STAGES.flatMap((s) =>
          s.agents.filter((a) => !a.det).map((a) => ({ ...a, stage: s.label })),
        ).map((a) => (
          <div
            key={a.name}
            className="rounded-2xl border border-zinc-200 dark:border-white/[0.08] bg-zinc-50 dark:bg-white/[0.02] p-4 transition-[transform,box-shadow] duration-200 ease-out hover:-translate-y-0.5 hover:shadow-[0_12px_32px_rgba(0,0,0,0.35)]"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-mono text-xs text-emerald-800 dark:text-sage-300">
                {a.name}
              </span>
              <span className="shrink-0 rounded-full border border-zinc-200 dark:border-white/10 px-2 py-0.5 text-[10px] uppercase tracking-wider text-zinc-600 dark:text-zinc-500">
                {a.stage}
              </span>
            </div>
            <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">{a.role}</p>
          </div>
        ))}
      </div>

      <p className="mt-6 text-sm text-zinc-600 dark:text-zinc-500">
        The two ∅ engines run no language model at all — pure math. They get
        their own section below.{' '}
        <a href="#engines" className="text-emerald-800 dark:text-sage-300 hover:text-emerald-900 dark:hover:text-sage-200">
          Jump to the engines →
        </a>
      </p>
    </section>
  );
}
