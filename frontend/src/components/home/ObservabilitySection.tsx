import SectionHeader from './SectionHeader';
import { Card } from '../ui';
import { ArrowRightIcon, ChatIcon, DocIcon, SparkIcon } from '../ui/icons';

const PILLARS = [
  {
    icon: SparkIcon,
    title: 'Live execution graph',
    body: 'All 12 nodes on one canvas — the active node carries a soft light-sweep shimmer, finished ones settle. You see exactly where the run is, at a glance.',
  },
  {
    icon: ChatIcon,
    title: 'Streaming event log',
    body: 'Every node emission streams over SSE and replays history on connect. Critic verdicts, redesign loops, escalations — nothing happens off the record.',
  },
  {
    icon: DocIcon,
    title: 'Per-agent inspector',
    body: 'Click any node to see what it saw and what it produced: inputs, prompts, drafts, critiques. The full reasoning chain, preserved.',
  },
];

export default function ObservabilitySection() {
  return (
    <section id="observability" className="scroll-mt-20">
      <SectionHeader
        kicker="Observability"
        title="The black box, opened."
        sub="A multi-agent system you can't inspect is a liability. Every run exposes its execution graph, its event stream, and each agent's inputs and outputs — live, while it runs."
      />

      <div className="mt-12 grid gap-3 lg:grid-cols-3">
        {PILLARS.map(({ icon: Icon, title, body }) => (
          <Card key={title} className="p-6">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-sage-400/10 text-emerald-800 dark:text-sage-300">
              <Icon className="h-5 w-5" />
            </div>
            <h3 className="mt-4 text-base font-semibold text-zinc-900 dark:text-zinc-100">{title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">{body}</p>
          </Card>
        ))}
      </div>

      <div className="mt-8 text-center">
        <a href="#recent-runs" className="inline-flex items-center gap-2 text-sm font-medium text-emerald-800 dark:text-sage-300 hover:text-emerald-900 dark:hover:text-sage-200">
          Open a recent run's mission control
          <ArrowRightIcon className="h-4 w-4" />
        </a>
      </div>
    </section>
  );
}
