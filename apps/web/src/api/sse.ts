// Server-sent events for POST /chat/stream. The browser's EventSource can only
// send a GET without a body, so the stream is read from fetch and parsed here.

import { API_BASE, ApiError, toApiError } from './client';
import type { ChatRequest, ChatResponse, Route, Verdict } from './types';

export type ChatEvent =
  | { type: 'routing'; verdict: Verdict; route: Route | null }
  | { type: 'delta'; text: string }
  | { type: 'final'; data: ChatResponse }
  | { type: 'error'; code: string; message: string };

/** Split a buffer into complete frames, keeping the unfinished tail. */
export function splitFrames(buffer: string): { frames: string[]; rest: string } {
  const parts = buffer.replace(/\r\n/g, '\n').split('\n\n');
  const rest = parts.pop() ?? '';
  return { frames: parts, rest };
}

/** Parse one frame. Keepalive comments and unknown events give null. */
export function parseFrame(frame: string): ChatEvent | null {
  let event = '';
  const data: string[] = [];
  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) {
      event = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      data.push(line.slice(5).replace(/^ /, ''));
    }
  }
  if (data.length === 0) {
    return null;
  }
  const payload: unknown = JSON.parse(data.join('\n'));
  switch (event) {
    case 'routing':
    case 'delta':
    case 'error':
      return { type: event, ...(payload as object) } as ChatEvent;
    case 'final':
      return { type: 'final', data: payload as ChatResponse };
    default:
      return null;
  }
}

export async function* readEvents(stream: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const { frames, rest } = splitFrames(done ? `${buffer}\n\n` : buffer);
      buffer = rest;
      for (const frame of frames) {
        const event = parseFrame(frame);
        if (event !== null) {
          yield event;
        }
      }
      if (done) {
        return;
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/** Send a message and report each event. Rejects if the reply never completes. */
export async function streamChat(
  payload: ChatRequest,
  onEvent: (event: ChatEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok || response.body === null) {
    throw await toApiError(response);
  }
  let finished = false;
  for await (const event of readEvents(response.body)) {
    finished ||= event.type === 'final' || event.type === 'error';
    onEvent(event);
  }
  if (!finished) {
    throw new ApiError(0, 'connection_lost', 'the reply ended early');
  }
}
