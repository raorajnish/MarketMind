import type { RunEvent } from '../../api/types';

export interface NodeDef {
  id: string;
  label: string;
  /** pipeline column 0..5 */
  lane: number;
  deterministic?: boolean;
}

export const NODES: NodeDef[] = [
  { id: 'market_intel', label: 'Market Intel', lane: 0 },
  { id: 'brand_architect', label: 'Brand Architect', lane: 0 },
  { id: 'video_director', label: 'Video Director', lane: 1 },
  { id: 'social_copywriter', label: 'Social Copywriter', lane: 1 },
  { id: 'seo_strategist', label: 'SEO Strategist', lane: 1 },
  { id: 'keyword_graph_engine', label: 'Keyword Graph', lane: 2, deterministic: true },
  { id: 'timing_optimizer', label: 'Timing Optimizer', lane: 2, deterministic: true },
  { id: 'critic', label: 'Critic', lane: 3 },
  { id: 'localization_specialist', label: 'Localization', lane: 4 },
  { id: 'visual_designer', label: 'Visual Designer', lane: 5 },
  { id: 'video_producer', label: 'Video Producer', lane: 5 },
  { id: 'account_manager', label: 'Account Mgr', lane: 6 },
];

export const NODE_MAP: Record<string, NodeDef> = Object.fromEntries(
  NODES.map((n) => [n.id, n]),
);

export function nodeLabel(id: string): string {
  return NODE_MAP[id]?.label ?? id;
}

export type NodeState = 'queued' | 'active' | 'done' | 'failed';

/**
 * Derive per-node execution state from the accumulated event stream.
 * - node_started / llm_called      -> active
 * - node_completed                 -> done
 * - node_failed / run_failed       -> failed
 */
export function deriveNodeStates(events: RunEvent[]): Record<string, NodeState> {
  const states: Record<string, NodeState> = {};
  for (const n of NODES) states[n.id] = 'queued';

  for (const e of events) {
    if (e.type === 'run_failed' && !e.node) {
      for (const id of Object.keys(states)) {
        if (states[id] === 'active') states[id] = 'failed';
      }
      continue;
    }
    const id = e.node;
    if (!id || !(id in states)) continue;
    switch (e.type) {
      case 'node_started':
        states[id] = 'active';
        break;
      case 'llm_called':
        if (states[id] === 'queued') states[id] = 'active';
        break;
      case 'artifact_written':
      case 'deterministic_computed':
        if (states[id] === 'queued') states[id] = 'active';
        break;
      case 'node_completed':
        states[id] = 'done';
        break;
      case 'node_failed':
      case 'run_failed':
        states[id] = 'failed';
        break;
      default:
        break;
    }
  }
  return states;
}

/** Overall run mode: live if any event ran live, else demo (or '—' when unknown). */
export function deriveMode(events: RunEvent[]): 'live' | 'demo' | '—' {
  if (events.some((e) => e.mode === 'live')) return 'live';
  return events.length > 0 ? 'demo' : '—';
}
