import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import type { RunSummary } from '../api/types';
import {
  Badge,
  Button,
  EmptyState,
  Skeleton,
  Stat,
  statusBadge,
} from '../components/ui';
import {
  ArrowRightIcon,
  CheckIcon,
  ChevronRightIcon,
  InboxIcon,
} from '../components/ui/icons';
import HeroPreview from '../components/home/HeroPreview';
import SectionHeader from '../components/home/SectionHeader';
import BriefForm from '../components/home/BriefForm';
import PipelineSection from '../components/home/PipelineSection';
import CriticSection from '../components/home/CriticSection';
import EnginesSection from '../components/home/EnginesSection';
import ObservabilitySection from '../components/home/ObservabilitySection';
import RegionsSection from '../components/home/RegionsSection';

const HERO_STATS = [
  { label: 'AI agents', value: '10', hint: 'strict role segregation' },
  { label: 'Graph nodes', value: '12', hint: 'agents + engines' },
  { label: 'Regions', value: '2', hint: 'India + United States' },
  { label: 'LLM calls in math layer', value: '0', hint: 'provably pure' },
];

function RecentRuns() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getHistory()
      .then(setRuns)
      .catch(() => setRuns([]))
      .finally(() => setLoading(false));
  }, []);

  return (
    <section id="recent-runs" className="scroll-mt-20">
      <div className="mb-6 flex items-center justify-between">
        <SectionHeader kicker="Live from the backend" title="Recent runs" />
        <span className="flex shrink-0 items-center gap-1.5 text-xs text-zinc-600 dark:text-zinc-500">
          <CheckIcon className="h-3.5 w-3.5 text-emerald-700 dark:text-sage-400" />
          live
        </span>
      </div>
      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
      ) : runs.length === 0 ? (
        <EmptyState
          icon={<InboxIcon className="h-6 w-6" />}
          title="No campaigns yet"
          description="Launch your first campaign above and it will appear here with live status."
          action={
            <a href="#new-campaign">
              <Button variant="secondary">Create one</Button>
            </a>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-zinc-200 dark:border-white/[0.08]">
          {runs.map((run, i) => (
            <Link
              key={run.run_id}
              to={`/run/${run.run_id}/admin`}
              className={[
                'flex items-center justify-between gap-4 bg-white/90 dark:bg-black/40 px-5 py-4 transition-colors hover:bg-zinc-50 dark:hover:bg-white/[0.03]',
                i > 0 ? 'border-t border-zinc-200 dark:border-white/[0.06]' : '',
              ].join(' ')}
            >
              <div className="min-w-0">
                <div className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
                  {run.product_name}
                </div>
                <div className="mt-0.5 truncate font-mono text-xs text-zinc-600 dark:text-zinc-500">
                  {run.run_id} · {new Date(run.created_at).toLocaleString()}
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <Badge variant={statusBadge(run.status)}>{run.status}</Badge>
                <ChevronRightIcon className="h-4 w-4 text-zinc-600" />
              </div>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

export default function Home() {
  return (
    <main className="flex-1 bg-zinc-50 dark:bg-zinc-950">
      {/* HERO */}
      <section className="hero-grid relative overflow-hidden">
        <div className="mx-auto max-w-7xl px-4 pb-20 pt-16 sm:px-6 sm:pt-24">
          <div className="grid items-center gap-12 lg:grid-cols-2 lg:gap-16">
            <div>
              <Badge variant="info" pulse>
                Multi-agent campaign engine
              </Badge>
              <h1 className="mt-6 max-w-2xl text-5xl font-semibold leading-[1.02] tracking-tight text-zinc-950 dark:text-zinc-50 sm:text-6xl lg:text-7xl">
                One brief in.
                <br />
                <span className="text-emerald-800 dark:text-sage-300">A campaign out.</span>
              </h1>
              <p className="mt-6 max-w-xl text-base leading-relaxed text-zinc-600 dark:text-zinc-400 sm:text-lg">
                Ten specialized agents research, write, design, and film. A critic
                scores every asset and rejects the weak ones — in the open. Two
                zero-LLM engines do the math. You watch every step, live.
              </p>
              <div className="mt-9 flex flex-wrap gap-3">
                <a href="#new-campaign">
                  <Button size="lg">
                    Launch a campaign
                    <ArrowRightIcon className="h-4 w-4" />
                  </Button>
                </a>
                <a href="#how-it-works">
                  <Button size="lg" variant="secondary">
                    How it works
                  </Button>
                </a>
              </div>
            </div>
            <HeroPreview />
          </div>
        </div>
      </section>

      {/* STATS STRIP */}
      <section className="border-b border-zinc-200 dark:border-white/[0.06]">
        <div className="mx-auto grid max-w-7xl grid-cols-2 gap-6 px-4 py-10 sm:grid-cols-4 sm:px-6">
          {HERO_STATS.map((s) => (
            <Stat key={s.label} label={s.label} value={s.value} hint={s.hint} />
          ))}
        </div>
      </section>

      {/* BRIEF — the core CTA */}
      <section id="new-campaign" className="scroll-mt-20">
        <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 sm:py-16">
          <header className="mb-5">
            <h2 className="text-2xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50 sm:text-3xl">
              Create a campaign
            </h2>
            <p className="mt-1.5 text-sm text-zinc-600 dark:text-zinc-400">
              Tell the agents what you’re launching, or start with a sample brief.
            </p>
          </header>
          <BriefForm />
        </div>
      </section>

      <div className="mx-auto max-w-7xl space-y-24 px-4 pb-28 sm:space-y-32 sm:px-6">
        <PipelineSection />
        <CriticSection />
        <EnginesSection />
        <ObservabilitySection />
        <RegionsSection />
        <RecentRuns />
      </div>

      {/* FINAL CTA */}
      <section className="border-t border-zinc-200 dark:border-white/[0.06]">
        <div className="mx-auto max-w-7xl px-4 py-24 text-center sm:px-6 sm:py-32">
          <p className="font-mono text-[11px] font-medium uppercase tracking-[0.18em] text-emerald-800 dark:text-sage-300">
            Your turn
          </p>
          <h2 className="mx-auto mt-4 max-w-2xl text-4xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50 sm:text-5xl">
            One brief. Nine agents.
            <br />
            <span className="text-emerald-800 dark:text-sage-300">Zero guesswork.</span>
          </h2>
          <p className="mx-auto mt-5 max-w-xl text-base leading-relaxed text-zinc-600 dark:text-zinc-400">
            Watch a full campaign get researched, written, judged, and localized —
            with every rejection and every score visible along the way.
          </p>
          <div className="mt-9">
            <a href="#new-campaign">
              <Button size="lg">
                Write your brief
                <ArrowRightIcon className="h-4 w-4" />
              </Button>
            </a>
          </div>
        </div>
      </section>

      <footer className="border-t border-zinc-200 dark:border-white/[0.06]">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-2 px-4 py-6 text-xs text-zinc-600 sm:flex-row sm:items-center sm:px-6">
          <span>MarketMind AI — autonomous creative, marketing & campaign engine</span>
          <span>LangGraph orchestrator · deterministic math layer · observable critic</span>
        </div>
      </footer>
    </main>
  );
}
