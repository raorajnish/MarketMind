/**
 * Shared API types for the MarketMind AI frontend.
 * These mirror the backend contract exactly — the admin console agent
 * imports these, so changes here must stay in sync with the backend.
 */

export interface CompanyProfile {
  name: string;
  website: string;
  description: string;
  audience: string;
  brand_voice: string;
  guardrails: string;
}

export interface Brief {
  product_name: string;
  description: string;
  target_audience: string;
  tone_hints: string;
  launch_window: string; // ISO date string
  video_duration: number; // 5 | 10 | 15 seconds -> 1 | 2 | 3 scenes
  regions?: string[]; // target market codes, e.g. ['IN', 'US']
  reference_image_url?: string; // optional pasted product image URL
  reference_image_ref?: string; // upload token from POST /api/uploads/reference
  company_profile?: CompanyProfile | null;
  rerun_of?: string | null;
}

export interface RunSummary {
  run_id: string;
  product_name: string;
  status: string;
  created_at: string;
}

export type AssetStatus = 'draft' | 'approved' | 'revised' | 'escalated';
export type Verdict = 'approve' | 'revise' | 'escalate';

export interface Asset {
  id: string;
  type: string;
  version: number;
  content: any;
  status: AssetStatus | string;
  region?: string;
  source_asset_id?: string;
}

export interface Critique {
  asset_id: string;
  version: number;
  scores: Record<string, number>;
  verdict: Verdict;
  feedback: string;
}

export interface KeywordNetwork {
  nodes: { id: string; label: string }[];
  edges: { source: string; target: string; weight: number }[];
  pagerank: Record<string, number>;
}

export interface TimingRow {
  date: string;
  region: string;
  platform: string;
  asset_id: string;
  slot: string;
  weight: number;
  rationale: string;
}

export interface CampaignSnapshot {
  brief: Brief;
  assets: Asset[];
  asset_history?: Asset[];
  package?: { summary?: string };
  critiques: Critique[];
  keyword_network?: KeywordNetwork;
  timing_grid?: TimingRow[];
  escalations: any[];
  status: string;
}

export interface RunEvent {
  id?: number;
  type: string;
  run_id: string;
  ts: string;
  node?: string;
  mode: 'live' | 'demo';
  data: any;
}

/* ------------------------------------------------------------------ */
/* Settings (provider configuration + agent registry)                  */
/* ------------------------------------------------------------------ */

/** Provider settings for the global scope or one agent. The server
 *  always masks api_key (null) — key_set tells whether a key is stored.
 *  When the named key vault is in use, key_id points at a vault entry
 *  instead of an inline api_key. */
export interface ProviderSettings {
  provider: string;
  base_url: string;
  api_key: string | null;
  key_id?: string | null;
  key_set: boolean;
  model: string;
  temperature: number;
}

/** Named key vault entry. The raw key value is never returned. */
export interface KeyVaultEntry {
  id: string;
  name: string;
  provider: string;
  key_set: boolean;
  base_url?: string | null;
}

/** POST /api/settings/keys request body. */
export interface CreateKeyRequest {
  name: string;
  provider: string;
  api_key: string;
  base_url?: string;
}

/** POST /api/chat response. */
export interface ChatResponse {
  reply: string;
  action_taken: 'answered' | 'routed';
  agent?: string;
  agents?: string[];
  instruction?: string;
  events?: RunEvent[];
}

export interface PersistedChatMessage {
  id: number;
  run_id: string;
  role: 'user' | 'assistant';
  text: string;
  meta?: {
    routedTo?: string;
    agents?: string[];
    events?: RunEvent[];
  };
  ts: string;
}

export interface AgentProviderSettings extends ProviderSettings {
  use_global: boolean;
}

export interface SettingsResponse {
  global: ProviderSettings;
  agents: Record<string, AgentProviderSettings>;
  agent_names: string[];
}

export interface AgentInfo {
  name: string;
  role: string;
  system_prompt: string;
}

/** Provider registry entry from GET /api/providers. */
export interface ProviderInfo {
  id: string;
  label: string;
  models: string[];
}

export interface ConnectionTestResult {
  ok: boolean;
  latency_ms?: number;
  model?: string;
  error?: string;
}

export interface ConnectionTestRequest {
  provider?: string;
  model?: string;
  api_key?: string;
  /** Named vault key to test (alternative to an inline api_key). */
  key_id?: string;
  agent?: string;
}

/** GET /api/providers/{id}/models response. */
export interface ProviderModelsResponse {
  provider: string;
  models: string[];
  live: boolean;
  source: 'live' | 'curated';
  cached?: boolean;
  hint?: string;
  error?: string;
}

export type SettingsScope = 'global' | 'agent';

/* ---------------- shareable client links ---------------- */

/** POST /api/campaigns/{run_id}/share response. */
export interface ShareLink {
  token: string;
  url: string;
}

/** plan block inside the read-only client report. */
export interface SharePlan {
  summary: string;
  audience: string;
  channels: string[];
  objectives: string[];
}

/** One row of the report's timing summary. */
export interface ShareTimingRow {
  region: string;
  date: string;
  platform: string;
  slot: string;
}

/** GET /api/share/{token} response — the read-only client report. */
export interface ShareReport {
  run_id: string;
  product_name: string;
  created_at: string;
  regions: string[];
  brief: Brief;
  plan: SharePlan;
  assets_by_region: Record<string, Asset[]>;
  tone_guidelines: string[];
  keyword_highlights: string[];
  timing_summary: ShareTimingRow[];
}
