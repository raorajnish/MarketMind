import type {
  AgentInfo,
  Brief,
  CampaignSnapshot,
  ChatResponse,
  CompanyProfile,
  ConnectionTestRequest,
  ConnectionTestResult,
  CreateKeyRequest,
  KeyVaultEntry,
  PersistedChatMessage,
  ProviderInfo,
  ProviderModelsResponse,
  RunSummary,
  SettingsResponse,
  SettingsScope,
  ShareLink,
  ShareReport,
} from './types';

const BASE =
  (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ??
  'http://localhost:8000';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === 'string') detail = body.detail;
    } catch {
      /* ignore — fall back to status text */
    }
    throw new Error(detail);
  }
  // DELETE-style endpoints may answer 204 with no body.
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  getSession(): Promise<{ authenticated: boolean }> {
    return request('/api/session');
  },
  signIn(token: string): Promise<{ authenticated: boolean }> {
    return request('/api/session', { method: 'POST', body: JSON.stringify({ token }) });
  },
  createCampaign(brief: Brief): Promise<{ run_id: string; status: string }> {
    return request('/api/campaigns', {
      method: 'POST',
      body: JSON.stringify(brief),
    });
  },

  async rerunCampaign(id: string): Promise<{ run_id: string; status: string }> {
    try {
      return await request(`/api/campaigns/${encodeURIComponent(id)}/rerun`, { method: 'POST' });
    } catch (error) {
      if (error instanceof Error && error.message === 'Not Found') {
        throw new Error('The running backend does not have the rerun endpoint. Restart the backend and try again.');
      }
      throw error;
    }
  },

  getCompanyProfile(signal?: AbortSignal): Promise<CompanyProfile> {
    return request('/api/company-profile', { signal });
  },

  saveCompanyProfile(profile: CompanyProfile): Promise<CompanyProfile> {
    return request('/api/company-profile', { method: 'PUT', body: JSON.stringify(profile) });
  },

  /** Upload an optional reference product image; returns a token for the brief. */
  async uploadReference(file: File): Promise<{ ref_id: string }> {
    const form = new FormData();
    form.append('file', file);
    // NOTE: no Content-Type header — the browser sets multipart + boundary.
    const res = await fetch(`${BASE}/api/uploads/reference`, {
      method: 'POST',
      credentials: 'include',
      body: form,
    });
    if (!res.ok) {
      let detail = `${res.status} ${res.statusText}`;
      try {
        const body = await res.json();
        if (body && typeof body.detail === 'string') detail = body.detail;
      } catch {
        /* ignore — fall back to status text */
      }
      throw new Error(detail);
    }
    return (await res.json()) as { ref_id: string };
  },

  getCampaign(id: string, signal?: AbortSignal): Promise<CampaignSnapshot> {
    return request(`/api/campaigns/${encodeURIComponent(id)}`, { signal });
  },

  getHistory(): Promise<RunSummary[]> {
    return request('/api/campaigns');
  },

  retryFailed(
    id: string,
    nodes?: string[],
  ): Promise<{ run_id: string; retried_nodes: string[]; events: import('./types').RunEvent[] }> {
    return request(`/api/campaigns/${encodeURIComponent(id)}/retry-failed`, {
      method: 'POST',
      body: JSON.stringify(nodes ? { nodes } : {}),
    });
  },

  updateAssetStatus(
    runId: string,
    assetId: string,
    status: 'approved' | 'escalated' | 'draft',
  ): Promise<{ run_id: string; asset_id: string; status: string }> {
    return request(
      `/api/campaigns/${encodeURIComponent(runId)}/assets/${encodeURIComponent(assetId)}/status`,
      {
        method: 'POST',
        body: JSON.stringify({ status }),
      },
    );
  },

  eventsUrl(id: string): string {
    return `${BASE}/api/campaigns/${encodeURIComponent(id)}/events`;
  },
};

/** Thrown by shareApi.getShare when the token is unknown or revoked (HTTP 404). */
export class ShareNotFoundError extends Error {
  constructor() {
    super('This link is invalid or has been revoked.');
    this.name = 'ShareNotFoundError';
  }
}

export const shareApi = {
  /**
   * Mint a shareable client link for a run. Returns the token and the
   * path (e.g. "/share/<token>"). Throws when the run is unknown (404).
   */
  createShare(runId: string): Promise<ShareLink> {
    return request(`/api/campaigns/${encodeURIComponent(runId)}/share`, {
      method: 'POST',
    });
  },

  /**
   * Fetch the read-only client report for a share token.
   * Throws ShareNotFoundError on 404; any other failure becomes Error.
   */
  async getShare(token: string): Promise<ShareReport> {
    const res = await fetch(
      `${BASE}/api/share/${encodeURIComponent(token)}`,
      { headers: { 'Content-Type': 'application/json' } },
    );
    if (res.status === 404) throw new ShareNotFoundError();
    if (!res.ok) {
      let detail = `${res.status} ${res.statusText}`;
      try {
        const body = await res.json();
        if (body && typeof body.detail === 'string') detail = body.detail;
      } catch {
        /* ignore — fall back to status text */
      }
      throw new Error(detail);
    }
    return (await res.json()) as ShareReport;
  },
};

export const settingsApi = {
  /** Masked provider settings (global + per-agent). api_key is always null. */
  getSettings(): Promise<SettingsResponse> {
    return request('/api/settings');
  },

  /**
   * Update provider settings. Send api_key as '' to keep the existing key.
   * Returns the refreshed masked settings.
   */
  updateSettings(
    scope: SettingsScope,
    patch: Record<string, unknown>,
    agent?: string,
  ): Promise<SettingsResponse> {
    return request('/api/settings', {
      method: 'PUT',
      body: JSON.stringify({ scope, agent, patch }),
    });
  },

  /** Agent registry: name, role, and full system prompt per agent. */
  getAgents(): Promise<AgentInfo[]> {
    return request('/api/agents');
  },

  /** Provider registry: id, label, and default models per provider. */
  getProviders(): Promise<ProviderInfo[]> {
    return request('/api/providers');
  },

  /**
   * Live model list for a provider. Returns the models the stored key can
   * actually call (10-min server cache), or curated defaults when no key is
   * stored. Pass refresh=true to bypass the cache.
   */
  getProviderModels(
    providerId: string,
    refresh = false,
  ): Promise<ProviderModelsResponse> {
    return request(
      `/api/providers/${encodeURIComponent(providerId)}/models${refresh ? '?refresh=1' : ''}`,
    );
  },

  /**
   * Ping a provider with a tiny chat completion. Pass api_key to test an
   * unsaved key; omit it to test the stored key. Returns {ok, ...}.
   */
  testConnection(req: ConnectionTestRequest): Promise<ConnectionTestResult> {
    return request('/api/settings/test', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  },

  /**
   * Named key vault. Raw key values are never returned; DELETE answers 400
   * when the key is still referenced by a provider config. These routes may
   * not exist yet while the backend lands — callers should treat any failure
   * as "vault unavailable" and degrade gracefully.
   */
  listKeys(): Promise<KeyVaultEntry[]> {
    return request('/api/settings/keys');
  },

  addKey(req: CreateKeyRequest): Promise<KeyVaultEntry> {
    return request('/api/settings/keys', {
      method: 'POST',
      body: JSON.stringify(req),
    });
  },

  deleteKey(id: string): Promise<void> {
    return request(`/api/settings/keys/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
  },
};

export const chatApi = {
  history(run_id?: string): Promise<{ run_id: string | null; messages: PersistedChatMessage[] }> {
    const q = run_id ? `?run_id=${encodeURIComponent(run_id)}` : '';
    return request(`/api/chat${q}`);
  },
  /**
   * Campaign assistant. Throws when the chat backend is unavailable or
   * errors; callers must show a friendly inline error instead of crashing.
   */
  send(message: string, run_id?: string): Promise<ChatResponse> {
    return request('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ message, run_id }),
    });
  },
  async stream(
    message: string,
    run_id: string | undefined,
    handlers: {
      onRouted?: (info: { agent: string; instruction: string; reply: string }) => void;
      onEvent?: (event: import('./types').RunEvent) => void;
    },
    signal?: AbortSignal,
  ): Promise<ChatResponse> {
    const res = await fetch(`${BASE}/api/chat/stream`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message, run_id }),
      signal,
    });
    if (!res.ok || !res.body) {
      throw new Error(`${res.status} ${res.statusText}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    let finalResult: ChatResponse | null = null;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split('\n');
      buf = lines.pop() ?? '';
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        const msg = JSON.parse(trimmed) as
          | { type: 'routed'; agent: string; instruction: string; reply: string }
          | { type: 'event'; event: import('./types').RunEvent }
          | { type: 'done'; result: ChatResponse }
          | { type: 'error'; detail: string };
        if (msg.type === 'routed') handlers.onRouted?.(msg);
        else if (msg.type === 'event') handlers.onEvent?.(msg.event);
        else if (msg.type === 'error') throw new Error(msg.detail || 'Agent failed');
        else if (msg.type === 'done') finalResult = msg.result;
      }
    }
    if (!finalResult) throw new Error('Stream ended without a response');
    return finalResult;
  },
};

export { BASE as apiBase };
