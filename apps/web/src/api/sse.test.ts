import { describe, expect, it } from 'vitest';

import { parseFrame, readEvents, splitFrames, type ChatEvent } from './sse';

async function read(bytes: Uint8Array, size: number): Promise<ChatEvent[]> {
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (let at = 0; at < bytes.length; at += size) {
        controller.enqueue(bytes.slice(at, at + size));
      }
      controller.close();
    },
  });
  const events: ChatEvent[] = [];
  for await (const event of readEvents(stream)) {
    events.push(event);
  }
  return events;
}

describe('server-sent events', () => {
  it('keeps an unfinished frame for later', () => {
    expect(splitFrames('a\r\n\r\nb\n\nc')).toEqual({ frames: ['a', 'b'], rest: 'c' });
  });

  it('skips keepalives and unknown events', () => {
    expect(parseFrame(': keepalive')).toBeNull();
    expect(parseFrame('event: other\ndata: {}')).toBeNull();
  });

  it.each([1, 2, 3, 7, 1000])('decodes Sinhala split into pieces of %i bytes', async (size) => {
    const text =
      'event: delta\ndata: {"text":"ආයුබෝවන්"}\n\n: keepalive\n\nevent: delta\ndata: {"text":"!"}\n\n';
    expect(await read(new TextEncoder().encode(text), size)).toEqual([
      { type: 'delta', text: 'ආයුබෝවන්' },
      { type: 'delta', text: '!' },
    ]);
  });
});
