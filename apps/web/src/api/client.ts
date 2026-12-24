// Typed calls to the API. Paths are rooted at /api, which nginx and the Vite dev
// server forward to the backend. The session cookie is HttpOnly, so the browser
// attaches it and no token is ever visible to this code.

import type {
  Appointment,
  Caller,
  ChatHistory,
  CodeSent,
  Config,
  Patient,
  Readiness,
  Thread,
} from './types';

export const API_BASE = '/api';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryAfter: number | null;

  constructor(status: number, code: string, message: string, retryAfter: number | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  const retryAfter = Number(response.headers.get('Retry-After')) || null;
  try {
    const { error } = (await response.json()) as { error: { code: string; message: string } };
    return new ApiError(response.status, error.code, error.message, retryAfter);
  } catch {
    // A proxy in between can answer with something other than our JSON envelope.
    return new ApiError(response.status, 'http_error', response.statusText, retryAfter);
  }
}

interface Options {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  signal?: AbortSignal | undefined;
}

async function send(path: string, { method = 'GET', body, signal }: Options): Promise<Response> {
  const response = await fetch(API_BASE + path, {
    method,
    ...(body === undefined
      ? {}
      : { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }),
    ...(signal ? { signal } : {}),
  });
  if (!response.ok) {
    throw await toApiError(response);
  }
  return response;
}

async function json<T>(path: string, options: Options = {}): Promise<T> {
  return (await (await send(path, options)).json()) as T;
}

async function empty(path: string, options: Options): Promise<void> {
  await send(path, options);
}

export const api = {
  config: (signal?: AbortSignal) => json<Config>('/config', { signal }),
  async readiness(signal?: AbortSignal): Promise<Readiness> {
    // A 503 here still carries the list of checks, which is what we want to show.
    const response = await fetch(`${API_BASE}/health/ready`, signal ? { signal } : {});
    return (await response.json()) as Readiness;
  },

  caller: (signal?: AbortSignal) => json<Caller>('/auth/session', { signal }),
  startGuest: () => empty('/auth/guest', { method: 'POST' }),
  sendCode: (phone: string) => json<CodeSent>('/auth/code', { method: 'POST', body: { phone } }),
  verifyCode: (phone: string, code: string) =>
    json<Patient>('/auth/verify', { method: 'POST', body: { phone, code } }),
  signOut: () => empty('/auth/logout', { method: 'POST' }),

  rename: (fullName: string) =>
    json<Patient>('/patients/me', { method: 'PATCH', body: { full_name: fullName } }),
  eraseAccount: () => empty('/patients/me', { method: 'DELETE' }),
  appointments: (signal?: AbortSignal) =>
    json<Appointment[]>('/patients/me/appointments', { signal }),

  threads: (signal?: AbortSignal) => json<Thread[]>('/sessions?limit=100', { signal }),
  createThread: () => json<Thread>('/sessions', { method: 'POST', body: {} }),
  deleteThread: (id: string) => empty(`/sessions/${id}`, { method: 'DELETE' }),
  history: (id: string, limit: number, offset: number, signal?: AbortSignal) =>
    json<ChatHistory>(`/chat/history?session_id=${id}&limit=${limit}&offset=${offset}`, {
      signal,
    }),
};
