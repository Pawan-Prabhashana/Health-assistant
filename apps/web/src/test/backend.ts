// A small in-memory stand-in for the API, typed against the real contract.

import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

import type {
  Appointment,
  Caller,
  ChatMessage,
  ChatResponse,
  Config,
  Patient,
  Thread,
} from '../api/types';

export const JOHN: Patient = {
  id: '00000000-0000-4000-8000-000000000001',
  mrn: 'P-10023',
  phone: '+94771234567',
  full_name: 'John Doe',
  status: 'stable',
  created_at: '2026-01-01T00:00:00Z',
};
export const THREAD_ID = '00000000-0000-4000-8000-0000000000aa';

export function reply(overrides: Partial<ChatResponse> = {}): ChatResponse {
  return {
    verdict: 'proceed',
    route: 'rag',
    answer: 'Visiting hours are 11:00 to 13:00.',
    citations: ['Visiting Hours: General'],
    structured: null,
    usage: null,
    latency_ms: 900,
    trace: [
      { node: 'guardrail', data: { in_scope: true, emergency: false }, ms: 300 },
      { node: 'router', data: { route: 'rag' }, ms: 400 },
      { node: 'cag', data: { candidate: true, score: 0.41 }, ms: 12 },
      { node: 'memory_recall', data: { messages: 0 }, ms: 4 },
      { node: 'patient_lookup', data: { signed_in: false }, ms: 1 },
      { node: 'decide', data: { verdict: 'proceed', route: 'rag' }, ms: null },
      { node: 'tool', data: { status: 'grounded' }, ms: 200 },
    ],
    ...overrides,
  };
}

export function sse(...events: [string, unknown][]): HttpResponse<string> {
  const body = events
    .map(([name, data]) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`)
    .join('');
  return new HttpResponse(body, { headers: { 'Content-Type': 'text/event-stream' } });
}

export function failure(status: number, code: string, headers = {}) {
  return HttpResponse.json({ error: { code, message: code, fields: [] } }, { status, headers });
}

class Backend {
  caller: Caller = { kind: 'none', patient: null };
  threads: Thread[] = [];
  messages: ChatMessage[] = [];
  appointments: Appointment[] = [];
  asked: string[] = [];
  mode: Config['assistant_mode'] = 'live';
  answer: (question: string) => Response = () => sse(...streamOf(reply()));

  reset(): void {
    Object.assign(this, new Backend());
  }
}

export function streamOf(response: ChatResponse): [string, unknown][] {
  return [
    ['routing', { verdict: response.verdict, route: response.route }],
    ...response.answer.split(/(?<= )/).map((text): [string, unknown] => ['delta', { text }]),
    ['final', response],
  ];
}

export const backend = new Backend();

const thread = (title: string): Thread => ({
  id: THREAD_ID,
  title,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
});

export const server = setupServer(
  http.get('/api/config', () =>
    HttpResponse.json({
      app_name: 'Sahana',
      app_env: 'development',
      version: '1.0.0',
      hospital_name: 'Test Hospital',
      hospital_timezone: 'Asia/Colombo',
      assistant_mode: backend.mode,
      features: {
        patient_records: true,
        knowledge_base: true,
        answer_cache: true,
        web_search: false,
      },
    } satisfies Config),
  ),
  http.get('/api/auth/session', () => HttpResponse.json(backend.caller)),
  http.post('/api/auth/guest', () => {
    backend.caller = { kind: 'guest', patient: null };
    return new HttpResponse(null, { status: 204 });
  }),
  http.post('/api/auth/code', () =>
    HttpResponse.json({ expires_in: 300, demo_code: '123456' }, { status: 202 }),
  ),
  http.post('/api/auth/verify', async ({ request }) => {
    const { code } = (await request.json()) as { code: string };
    if (code !== '123456') {
      return failure(400, 'invalid_code');
    }
    backend.caller = { kind: 'patient', patient: JOHN };
    return HttpResponse.json(JOHN);
  }),
  http.post('/api/auth/logout', () => new HttpResponse(null, { status: 204 })),
  http.get('/api/patients/me/appointments', () => HttpResponse.json(backend.appointments)),
  http.delete('/api/patients/me', () => new HttpResponse(null, { status: 204 })),
  http.get('/api/sessions', () =>
    backend.caller.kind === 'none'
      ? failure(401, 'unauthenticated')
      : HttpResponse.json(backend.threads),
  ),
  http.post('/api/sessions', () => {
    backend.threads = [thread('New conversation')];
    return HttpResponse.json(backend.threads[0], { status: 201 });
  }),
  http.delete(`/api/sessions/${THREAD_ID}`, () => {
    backend.threads = [];
    return new HttpResponse(null, { status: 204 });
  }),
  http.get('/api/chat/history', ({ request }) => {
    const query = new URL(request.url).searchParams;
    const [limit, offset] = [Number(query.get('limit')), Number(query.get('offset'))];
    const end = backend.messages.length - offset;
    return HttpResponse.json({
      session_id: THREAD_ID,
      total: backend.messages.length,
      messages: backend.messages.slice(Math.max(0, end - limit), Math.max(0, end)),
    });
  }),
  http.post('/api/chat/stream', async ({ request }) => {
    const { message } = (await request.json()) as { message: string };
    backend.asked.push(message);
    backend.threads = [thread(message)];
    return backend.answer(message);
  }),
);
