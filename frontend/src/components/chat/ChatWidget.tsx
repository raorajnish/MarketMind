import { useEffect, useRef, useState } from 'react';
import { useMatch } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { chatApi } from '../../api/client';
import type { RunEvent } from '../../api/types';
import { nodeLabel } from '../admin/nodes';
import { ChatIcon } from '../ui/icons';
import { cx } from '../../lib/cx';

interface ChatMessage {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  /** Shown as a small "critic → {agent}" pill above an assistant reply. */
  routedTo?: string;
  agents?: string[];
  instruction?: string;
  events?: RunEvent[];
  error?: boolean;
}

const GREETING: ChatMessage = {
  id: 0,
  role: 'assistant',
  text: "Hi — I'm the campaign assistant. Ask me about a run, or tell me what to change and I'll route it to the right agent.",
};

const OFFLINE_MESSAGE =
  "I couldn't reach the assistant — the chat backend isn't answering right now. Everything else on this page works fine; try again in a bit.";

/**
 * Floating campaign-assistant chat. Rendered once in App.tsx so it persists
 * across routes. Dark-glass overlay on purpose, so it reads the same on the
 * light client-preview page. Tolerant of the chat backend missing entirely.
 */
export function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([GREETING]);
  const [draft, setDraft] = useState('');
  const [activeTasks, setActiveTasks] = useState<Array<{ id: number; agent?: string; events: RunEvent[] }>>([]);
  const idRef = useRef(1);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const runMatch = useMatch('/run/:id/*');
  const runId = runMatch?.params.id;

  // Load persisted chat history whenever runId changes.
  useEffect(() => {
    let cancelled = false;
    chatApi
      .history(runId)
      .then((res) => {
        if (cancelled) return;
        if (Array.isArray(res.messages) && res.messages.length > 0) {
          const loaded: ChatMessage[] = res.messages.map((m) => ({
            id: idRef.current++,
            role: m.role,
            text: m.text,
            routedTo: m.meta?.routedTo,
            agents: m.meta?.agents,
            events: m.meta?.events,
          }));
          setMessages([GREETING, ...loaded]);
        } else {
          setMessages([GREETING]);
        }
      })
      .catch(() => {
        /* ignore if offline */
      });
    return () => {
      cancelled = true;
    };
  }, [runId]);

  // Focus the input whenever the panel opens; blur descendant focus on close
  // so aria-hidden on #chat-panel never blocks focus.
  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    } else {
      const panel = document.getElementById('chat-panel');
      if (panel && panel.contains(document.activeElement)) {
        (document.activeElement as HTMLElement).blur();
      }
    }
  }, [open]);

  // Escape closes; click-outside intentionally does NOT close.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open ]);

  // Keep the latest message in view.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, activeTasks, open]);

  const send = async () => {
    const text = draft.trim();
    if (!text) return;
    setDraft('');
    if (inputRef.current) inputRef.current.style.height = 'auto';
    inputRef.current?.focus();
    const taskId = idRef.current++;
    setMessages((m) => [...m, { id: taskId, role: 'user', text }]);
    setActiveTasks((prev) => [...prev, { id: taskId, events: [] }]);
    const ac = new AbortController();
    let timer = window.setTimeout(() => ac.abort(), 120_000);
    const bumpTimer = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => ac.abort(), 120_000);
    };
    try {
      const res = await chatApi.stream(
        text,
        runId,
        {
          onRouted: ({ agent }) => {
            bumpTimer();
            setActiveTasks((prev) =>
              prev.map((t) => (t.id === taskId ? { ...t, agent } : t)),
            );
          },
          onEvent: (evt) => {
            bumpTimer();
            setActiveTasks((prev) =>
              prev.map((t) =>
                t.id === taskId ? { ...t, events: [...t.events, evt] } : t,
              ),
            );
            window.dispatchEvent(
              new CustomEvent('campaign-updated', { detail: { runId, events: [evt] } }),
            );
          },
        },
        ac.signal,
      );
      if (res.action_taken === 'routed') {
        window.dispatchEvent(new CustomEvent('campaign-updated', { detail: { runId } }));
      }
      setMessages((m) => [
        ...m,
        {
          id: idRef.current++,
          role: 'assistant',
          text: res.reply || 'Done — no further details.',
          routedTo:
            res.action_taken === 'routed' ? res.agent || 'agent' : undefined,
          agents: res.agents,
          instruction: res.instruction,
          events: res.events,
        },
      ]);
    } catch (err) {
      const msg =
        err instanceof Error && err.name !== 'AbortError' && !/failed to fetch|networkerror/i.test(err.message)
          ? err.message
          : err instanceof Error && err.name === 'AbortError'
            ? 'The request timed out waiting for the agent.'
            : OFFLINE_MESSAGE;
      setMessages((m) => [
        ...m,
        { id: idRef.current++, role: 'assistant', text: msg, error: true },
      ]);
    } finally {
      window.clearTimeout(timer);
      setActiveTasks((prev) => prev.filter((t) => t.id !== taskId));
    }
  };

  return (
    <>
      {/* Floating launcher */}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={open ? 'Close campaign assistant' : 'Open campaign assistant'}
        aria-expanded={open}
        aria-controls="chat-panel"
        className={cx(
          'fixed bottom-5 right-5 z-50 flex items-center justify-center rounded-full',
          'border border-emerald-500/30 bg-white/95 text-emerald-700 shadow-[0_8px_28px_rgba(16,185,129,0.2)]',
          'dark:border-emerald-400/30 dark:bg-zinc-900/95 dark:text-emerald-300 dark:shadow-[0_8px_30px_rgba(0,0,0,0.6),0_0_0_1px_rgba(52,211,153,0.12)]',
          'backdrop-blur-xl backdrop-saturate-150 transition-all duration-200 ease-out',
          'hover:-translate-y-0.5 hover:scale-105 hover:border-emerald-400/60 hover:text-emerald-800 dark:hover:text-emerald-200',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/60 focus-visible:ring-offset-2 focus-visible:ring-offset-white dark:focus-visible:ring-offset-zinc-950',
        )}
        style={{ width: 54, height: 54 }}
      >
        {open ? (
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden>
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        ) : (
          <ChatIcon className="h-6 w-6" />
        )}
        {!open && activeTasks.length > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-emerald-500 px-1 text-[10px] font-bold text-zinc-950 shadow">
            {activeTasks.length}
          </span>
        )}
      </button>

      {/* Slide-in panel */}
      <div
        id="chat-panel"
        role="dialog"
        aria-label="Campaign assistant"
        aria-hidden={!open}
        className={cx(
          'chat-panel fixed right-0 top-0 z-50 flex h-full w-full flex-col sm:w-[390px]',
          'border-l border-white/50 bg-white/20 backdrop-blur-[6px] backdrop-saturate-150',
          'shadow-[inset_1px_0_0_rgba(255,255,255,0.65),inset_0_1px_0_rgba(255,255,255,0.45),-18px_0_50px_rgba(0,0,0,0.18)]',
          'dark:border-white/20 dark:bg-zinc-950/20',
          'dark:shadow-[inset_1px_0_0_rgba(255,255,255,0.22),inset_0_1px_0_rgba(255,255,255,0.14),-20px_0_60px_rgba(0,0,0,0.55)]',
          'before:pointer-events-none before:absolute before:inset-0 before:-z-10 before:bg-gradient-to-br before:from-white/25 before:via-transparent before:to-white/10 dark:before:from-white/[0.08] dark:before:via-transparent dark:before:to-white/[0.03]',
          open
            ? 'translate-x-0 opacity-100'
            : 'pointer-events-none translate-x-full opacity-0',
        )}
      >
        <div className="flex items-center justify-between border-b border-white/45 bg-white/65 px-4 py-3.5 backdrop-blur-2xl backdrop-saturate-[1.8] dark:border-white/[0.12] dark:bg-zinc-950/65">
          <div>
            <h2 className="text-sm font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
              Campaign assistant
            </h2>
            <p className="mt-0.5 text-[11px] text-zinc-600 dark:text-zinc-500">
              Ask, or tell me what to fix — I route to the right agent.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setOpen(false)}
            aria-label="Close chat"
            tabIndex={open ? 0 : -1}
            className="rounded-lg p-2 text-zinc-600 dark:text-zinc-500 transition-colors hover:bg-zinc-100 dark:hover:bg-white/[0.06] hover:text-zinc-800 dark:hover:text-zinc-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage-400/60"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" aria-hidden>
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>

        <div
          ref={scrollRef}
          className="flex-1 space-y-3 overflow-y-auto px-4 py-4"
          aria-live="polite"
        >
          {messages.map((m) =>
            m.role === 'user' ? (
              <div key={m.id} className="flex justify-end">
                <div className="max-w-[82%] rounded-[20px] rounded-br-[6px] bg-gradient-to-br from-emerald-600/90 to-teal-600/90 px-4 py-2.5 text-[13.5px] leading-relaxed text-white shadow-[0_4px_16px_rgba(16,185,129,0.2)] ring-1 ring-inset ring-white/25 backdrop-blur-xl dark:from-emerald-500/35 dark:to-teal-500/25 dark:text-emerald-50 dark:shadow-[0_4px_20px_rgba(0,0,0,0.35)] dark:ring-emerald-300/25">
                  <p className="whitespace-pre-wrap break-words">{m.text}</p>
                </div>
              </div>
            ) : (
              <div key={m.id} className="flex justify-start">
                <div className="max-w-[86%] space-y-1.5">
                  {(m.agents?.length ? m.agents : m.routedTo ? [m.routedTo] : []).length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {(m.agents?.length ? m.agents : [m.routedTo!]).map((ag, idx) => (
                        <span
                          key={`${ag}-${idx}`}
                          className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-emerald-800 ring-1 ring-inset ring-emerald-500/25 backdrop-blur-md dark:bg-emerald-500/20 dark:text-emerald-300 dark:ring-emerald-400/30"
                        >
                          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400" aria-hidden />
                          critic → {nodeLabel(ag)}
                        </span>
                      ))}
                    </div>
                  )}
                  <div
                    className={cx(
                      'rounded-[20px] rounded-bl-[6px] px-4 py-2.5 text-[13.5px] leading-relaxed backdrop-blur-xl',
                      m.error
                        ? 'bg-amber-50/85 text-amber-950 shadow-[0_4px_16px_rgba(245,158,11,0.1)] ring-1 ring-inset ring-amber-500/25 dark:bg-amber-950/55 dark:text-amber-200 dark:shadow-[0_4px_20px_rgba(0,0,0,0.35)] dark:ring-amber-400/25'
                        : 'bg-white/75 text-zinc-800 shadow-[0_4px_20px_rgba(0,0,0,0.08)] ring-1 ring-inset ring-black/[0.06] dark:bg-zinc-900/70 dark:text-zinc-100 dark:shadow-[0_6px_24px_rgba(0,0,0,0.4)] dark:ring-white/[0.12]',
                    )}
                  >
                    <div className="space-y-2 break-words [&_code]:rounded [&_code]:bg-black/10 dark:[&_code]:bg-white/10 [&_code]:px-1 [&_code]:py-0.5 [&_code]:font-mono [&_code]:text-xs [&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:bg-zinc-900 [&_pre]:p-2.5 [&_pre]:text-xs [&_pre]:text-zinc-100 [&_pre_code]:bg-transparent [&_pre_code]:p-0 [&_ul]:list-disc [&_ul]:pl-4 [&_ol]:list-decimal [&_ol]:pl-4">
                      <ReactMarkdown skipHtml remarkPlugins={[remarkGfm]}>
                        {m.text}
                      </ReactMarkdown>
                    </div>
                    {m.events && m.events.length > 0 && <AgentRunTrace events={m.events} />}
                  </div>
                </div>
              </div>
            ),
          )}
          {activeTasks.map((task) => (
            <div key={`task-${task.id}`} className="flex justify-start">
              <div className="max-w-[88%] space-y-1.5">
                {task.agent && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-emerald-800 dark:border-emerald-400/30 dark:bg-emerald-500/15 dark:text-emerald-300">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500 dark:bg-emerald-400" aria-hidden />
                    critic → {nodeLabel(task.agent)}
                  </span>
                )}
                <div className="rounded-[20px] rounded-bl-[6px] bg-white/75 px-4 py-2.5 text-[13.5px] text-zinc-700 shadow-[0_4px_20px_rgba(0,0,0,0.08)] ring-1 ring-inset ring-black/[0.06] backdrop-blur-xl dark:bg-zinc-900/70 dark:text-zinc-300 dark:shadow-[0_6px_24px_rgba(0,0,0,0.4)] dark:ring-white/[0.12]">
                  <span className="inline-flex items-center gap-2">
                    <span className="flex items-center gap-1" aria-hidden>
                      <span className="thinking-dot h-1.5 w-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400" />
                      <span className="thinking-dot h-1.5 w-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400 [animation-delay:180ms]" />
                      <span className="thinking-dot h-1.5 w-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400 [animation-delay:360ms]" />
                    </span>
                    {task.agent ? `Running ${nodeLabel(task.agent)}…` : 'Critic is thinking…'}
                  </span>
                  {task.events.length > 0 && (
                    <AgentRunTrace events={task.events} />
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        <div className="border-t border-white/45 bg-white/65 p-3 backdrop-blur-2xl backdrop-saturate-[1.8] dark:border-white/[0.12] dark:bg-zinc-950/65">
          <div className="flex items-end gap-2 rounded-2xl border border-white/60 bg-white/70 p-1.5 pl-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.75)] backdrop-blur-xl transition-colors focus-within:border-emerald-500/60 focus-within:ring-1 focus-within:ring-emerald-500/30 dark:border-white/[0.16] dark:bg-zinc-900/70 dark:shadow-[inset_0_1px_0_rgba(255,255,255,0.12)]">
            <label htmlFor="chat-input" className="sr-only">
              Message the campaign assistant
            </label>
            <textarea
              id="chat-input"
              ref={inputRef}
              rows={1}
              value={draft}
              tabIndex={open ? 0 : -1}
              onChange={(e) => {
                setDraft(e.target.value);
                e.target.style.height = 'auto';
                e.target.style.height = `${Math.min(e.target.scrollHeight, 112)}px`;
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
              placeholder="Ask about a run, or tell me what to fix…"
              className="max-h-28 min-h-[36px] flex-1 resize-none bg-transparent py-1.5 text-sm text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-500 dark:placeholder:text-zinc-400 focus:outline-none disabled:opacity-50"
            />
            <button
              type="button"
              onClick={send}
              disabled={!draft.trim()}
              tabIndex={open ? 0 : -1}
              aria-label="Send message"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white transition-colors hover:bg-emerald-500 dark:bg-emerald-500 dark:text-zinc-950 dark:hover:bg-emerald-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/60 disabled:cursor-not-allowed disabled:opacity-35"
            >
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M12 19V5M5 12l7-7 7 7" />
              </svg>
            </button>
          </div>
          <p className="mt-1.5 px-1 text-[10px] text-zinc-500 dark:text-zinc-500">
            Enter to send · Shift+Enter for a new line
          </p>
        </div>
      </div>
    </>
  );
}

function AgentRunTrace({ events }: { events: RunEvent[] }) {
  const actions = events
    .filter((e) => e.type === 'agent_action' && typeof e.data?.action === 'string')
    .map((e) => String(e.data.action));
  const artifacts = [...new Set(
    events
      .filter((e) => e.type === 'artifact_written' && typeof e.data?.id === 'string')
      .map((e) => String(e.data.id)),
  )];
  const done = events.find((e) => e.type === 'node_completed');
  const summary = typeof done?.data?.output_summary === 'string' ? done.data.output_summary : '';
  const latency = typeof done?.data?.latency_ms === 'number' ? done.data.latency_ms : null;

  if (!actions.length && !artifacts.length && !summary) return null;

  return (
    <div className="mt-2.5 rounded-xl border border-zinc-200/80 bg-white/70 p-2.5 text-xs dark:border-white/[0.08] dark:bg-black/30">
      {actions.length > 0 && (
        <ul className="space-y-1 text-zinc-600 dark:text-zinc-400">
          {actions.map((act, i) => (
            <li key={i} className="flex items-start gap-1.5">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-emerald-500/80" aria-hidden />
              <span>{act}</span>
            </li>
          ))}
        </ul>
      )}
      {artifacts.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {artifacts.map((id) => (
            <span
              key={id}
              className="rounded-md border border-emerald-500/25 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-800 dark:text-emerald-300"
            >
              {id}
            </span>
          ))}
        </div>
      )}
      {summary && (
        <div className="mt-2 flex items-center justify-between gap-2 border-t border-zinc-200/70 pt-1.5 text-[11px] text-zinc-700 dark:border-white/[0.07] dark:text-zinc-300">
          <span className="truncate font-medium">✓ {summary}</span>
          {latency !== null && latency > 0 && (
            <span className="shrink-0 font-mono text-[10px] text-zinc-400">
              {latency >= 1000 ? `${(latency / 1000).toFixed(1)}s` : `${latency}ms`}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
