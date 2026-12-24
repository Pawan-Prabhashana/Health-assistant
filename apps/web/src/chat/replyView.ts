import type { ChatMessage, Table, TraceEntry, Verdict } from '../api/types';
import type { Turn } from './useChat';

/** What one reply shows, whether it just arrived or was loaded from history. */
export interface ReplyView {
  text: string;
  verdict: Verdict | null;
  citations: string[];
  table: Table | null;
  trace: TraceEntry[];
  latencyMs: number | null;
  stopped: boolean;
  needsSignIn: boolean;
}

export function fromTurn(turn: Turn): ReplyView {
  const trace = turn.reply?.trace ?? [];
  return {
    text: turn.text,
    verdict: turn.verdict,
    citations: turn.reply?.citations ?? [],
    table: turn.reply?.structured ?? null,
    trace,
    latencyMs: turn.reply?.latency_ms ?? null,
    stopped: turn.stopped,
    needsSignIn: trace.some((entry) => entry.data.status === 'sign_in_required'),
  };
}

export function fromMessage(message: ChatMessage): ReplyView {
  const { verdict, citations, incomplete, latency_ms: latency } = message.metadata;
  return {
    text: message.content,
    verdict: typeof verdict === 'string' ? (verdict as Verdict) : null,
    citations: Array.isArray(citations) ? citations.map(String) : [],
    table: null,
    trace: [],
    latencyMs: typeof latency === 'number' ? latency : null,
    stopped: incomplete === true,
    needsSignIn: false,
  };
}
