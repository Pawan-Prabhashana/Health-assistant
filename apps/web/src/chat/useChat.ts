import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';

import { api, ApiError } from '../api/client';
import { changeCaller, keys } from '../api/queries';
import { streamChat } from '../api/sse';
import type { Caller, ChatResponse, Route, Verdict } from '../api/types';
import { explain } from '../lib/errors';
import { useConversation } from '../state/conversation';

export interface Turn {
  id: string;
  question: string;
  status: 'thinking' | 'writing' | 'done' | 'failed';
  route: Route | null;
  verdict: Verdict | null;
  text: string;
  reply: ChatResponse | null;
  stopped: boolean;
  problem: string | null;
}

let nextId = 0;

/** Sends messages and holds the turns made since this conversation was opened. */
export function useChat() {
  const client = useQueryClient();
  const [turns, setTurns] = useState<Turn[]>([]);
  const inFlight = useRef<AbortController | null>(null);
  const busy = turns.some((turn) => turn.status === 'thinking' || turn.status === 'writing');

  // Leaving the conversation stops its reply.
  useEffect(() => () => inFlight.current?.abort(), []);

  const ask = useCallback(
    async (question: string) => {
      const text = question.trim();
      if (text === '' || inFlight.current !== null) {
        return;
      }
      const controller = new AbortController();
      inFlight.current = controller;
      const id = `turn-${nextId++}`;
      const update = (change: (turn: Turn) => Partial<Turn>): void => {
        setTurns((all) =>
          all.map((turn) => (turn.id === id ? { ...turn, ...change(turn) } : turn)),
        );
      };

      setTurns((all) => [
        // A failed attempt at the same question is replaced, not repeated.
        ...all.filter((turn) => !(turn.status === 'failed' && turn.question === text)),
        {
          id,
          question: text,
          status: 'thinking',
          route: null,
          verdict: null,
          text: '',
          reply: null,
          stopped: false,
          problem: null,
        },
      ]);

      try {
        if (client.getQueryData<Caller>(keys.caller)?.kind === 'none') {
          await api.startGuest();
          changeCaller(client, { kind: 'guest', patient: null });
        }
        let { threadId } = useConversation.getState();
        if (threadId === null) {
          threadId = (await api.createThread()).id;
          if (controller.signal.aborted) {
            return;
          }
          useConversation.getState().attach(threadId);
        }
        await streamChat(
          { session_id: threadId, message: text },
          (event) => {
            if (event.type === 'routing') {
              update(() => ({ route: event.route, verdict: event.verdict }));
            } else if (event.type === 'delta') {
              update((turn) => ({ status: 'writing', text: turn.text + event.text }));
            } else if (event.type === 'final') {
              update(() => ({
                status: 'done',
                reply: event.data,
                text: event.data.answer,
                verdict: event.data.verdict as Verdict,
              }));
            } else {
              throw new ApiError(0, event.code, event.message);
            }
          },
          controller.signal,
        );
      } catch (error) {
        if (controller.signal.aborted) {
          update(() => ({ status: 'done', stopped: true }));
          return;
        }
        if (error instanceof ApiError && error.status === 401) {
          changeCaller(client, { kind: 'none', patient: null });
        }
        update(() => ({ status: 'failed', problem: explain(error) }));
      } finally {
        inFlight.current = null;
        // The first message names the conversation, and each one reorders the list.
        void client.invalidateQueries({ queryKey: keys.threads });
      }
    },
    [client],
  );

  const stop = useCallback(() => inFlight.current?.abort(), []);

  return { turns, busy, ask, stop };
}
