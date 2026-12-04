# Settings page

Developer-facing provider configuration + agent registry for the Campaign
Engine dashboard. Route: `/settings` (dark mission-control theme, like the
admin console). Linked from the header nav on every page.

## Sections

1. **Global provider card** — default LLM provider for all agents:
   `base_url`, `api_key` (password input; `••••••••` placeholder when a key
   is stored — the server never returns key values), `model` (text input with
   datalist suggestions: `gpt-4o`, `claude-3-5-sonnet-latest`,
   `llama-3.3-70b-versatile`), `temperature` (0–1 slider). Save → `PUT
   /api/settings` with `{scope: 'global', patch}`. Note under the card: keys
   are stored server-side and never displayed.
2. **Per-agent overrides** — one card per agent (8). A "Use global settings"
   switch; toggling it `PUT`s `{scope: 'agent', agent, patch: {use_global}}`
   immediately. When off, the card expands to the same four fields + a
   per-agent Save → `PUT {scope: 'agent', agent, patch}`.
3. **Agent registry** — read-only list from `GET /api/agents`: name, one-line
   role, and a collapsible monospace system-prompt viewer (scrollable,
   max-h-80). Shows an honest empty state if the endpoint isn't implemented.

## API shapes consumed

```ts
// GET /api/settings
interface SettingsResponse {
  global: ProviderSettings; // {base_url, api_key: null, key_set: bool, model, temperature}
  agents: Record<string, AgentProviderSettings>; // + use_global
  agent_names: string[];
}
// PUT /api/settings  {scope: 'global'|'agent', agent?: string, patch}
//   → returns refreshed SettingsResponse (masked).
//   Send api_key: '' inside patch to keep the existing key.
// GET /api/agents → [{name, role, system_prompt}]
```

Client helpers live in `src/api/client.ts` (`settingsApi.getSettings`,
`settingsApi.updateSettings`, `settingsApi.getAgents`); types in
`src/api/types.ts`. After every save the page refetches settings and shows a
brief "Saved" badge. Loading shows skeletons; failures show an EmptyState
with retry. The registry failing does not block the settings form.

## Files

- `src/pages/Settings.tsx` — page + GlobalCard / AgentCard / RegistrySection
- `src/components/settings/fields.tsx` — Field, TextInput, PasswordInput,
  TempSlider, Switch (dark-styled form primitives)
- `src/App.tsx` — added `/settings` route (additive)
- `src/components/layout/Header.tsx` — added "Settings" nav link (additive)
- `src/api/client.ts`, `src/api/types.ts` — settings API + types (additive)

## Backend dependency

At build time the backend had no `/api/settings` or `/api/agents`
endpoints yet. The page is coded defensively against the shapes above
(falls back to the 8 known agent names; registry degrades to an empty
state). The backend must implement these endpoints for the page to be
functional.
