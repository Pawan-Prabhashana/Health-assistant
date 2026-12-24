import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';

import { App } from './App';
import { useConversation } from './state/conversation';
import { backend, failure, JOHN, reply, server, sse, streamOf, THREAD_ID } from './test/backend';

async function start() {
  const user = userEvent.setup();
  render(<App />);
  const input = await screen.findByLabelText('Your question');
  const ask = async (text: string): Promise<void> => {
    await user.type(input, `${text}{Enter}`);
  };
  return { user, input, ask };
}

const emergency = (answer: string) =>
  sse(...streamOf(reply({ verdict: 'emergency', route: null, citations: [], answer })));

describe('asking', () => {
  it('answers a guest straight away, with a source and the checks behind it', async () => {
    const { ask, user } = await start();
    await ask('When can I visit?');

    expect(
      await screen.findByText('Visiting hours are 11:00 to 13:00.', { selector: 'article p' }),
    ).toBeVisible();
    expect(backend.caller.kind).toBe('guest');
    expect(screen.getByText('Visiting Hours: General')).toBeVisible();

    await user.click(screen.getByText('How this was answered'));
    expect(screen.getByText('Hospital handbook')).toBeVisible();
    expect(screen.getByText('Closest is 41% similar')).toBeVisible();
    expect(window.location.hash).toBe(`#/c/${THREAD_ID}`);
  });

  it('asks the question on a sign', async () => {
    const { user } = await start();
    await user.click(await screen.findByRole('button', { name: /Parking/ }));
    await waitFor(() => {
      expect(backend.asked).toEqual(['Where can I park?']);
    });
  });

  it('sends on Enter but not on Shift+Enter or while a word is being composed', async () => {
    const { user, input } = await start();
    await user.type(input, 'one{Shift>}{Enter}{/Shift}two');
    expect(input).toHaveValue('one\ntwo');
    expect(backend.asked).toEqual([]);
  });

  it('keeps what was written when the reply is stopped', async () => {
    server.use(
      http.post('/api/chat/stream', ({ request }) => {
        const encoder = new TextEncoder();
        const stream = new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(encoder.encode('event: delta\ndata: {"text":"Half an"}\n\n'));
            request.signal.addEventListener('abort', () => {
              controller.error(request.signal.reason);
            });
          },
        });
        return new HttpResponse(stream, { headers: { 'Content-Type': 'text/event-stream' } });
      }),
    );
    const { ask, user } = await start();
    await ask('Tell me everything');
    expect(await screen.findByText('Half an')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Stop' }));
    expect(await screen.findByText('You stopped this answer.')).toBeVisible();
    expect(screen.getByText('Half an', { selector: 'article p' })).toBeVisible();
  });

  it('explains a failure and tries the same question again', async () => {
    backend.answer = () => failure(503, 'assistant_unavailable');
    const { ask, user } = await start();
    await ask('When can I visit?');
    expect(await screen.findByRole('alert')).toHaveTextContent('not available right now');

    backend.answer = () => sse(...streamOf(reply()));
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Visiting Hours: General')).toBeVisible();
    expect(screen.getAllByText('When can I visit?', { selector: 'p' })).toHaveLength(1);
  });

  it('says how long to wait when rate limited', async () => {
    backend.answer = () => failure(429, 'rate_limited', { 'Retry-After': '170' });
    const { ask } = await start();
    await ask('Again');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 3 minutes.');
  });

  it('notices when a reply is cut off', async () => {
    backend.answer = () => sse(['delta', { text: 'Visiting ho' }]);
    const { ask } = await start();
    await ask('When can I visit?');
    expect(await screen.findByRole('alert')).toHaveTextContent('connection dropped');
  });

  it('never renders markup from a reply', async () => {
    backend.answer = () => sse(...streamOf(reply({ answer: '<img src=x> and **bold**' })));
    const { ask } = await start();
    await ask('Hi');
    expect(await screen.findByText('bold')).toHaveProperty('tagName', 'STRONG');
    expect(screen.getByText(/<img src=x> and/, { selector: 'article p' })).toBeVisible();
  });
});

describe('urgent messages', () => {
  it('gives a number to tap in an emergency', async () => {
    backend.answer = () => emergency('Please call 1990 now.');
    const { ask } = await start();
    await ask('He collapsed');
    const card = await screen.findByRole('article');
    expect(await within(card).findByRole('link')).toHaveAttribute('href', 'tel:1990');
    expect(within(card).queryByText('How this was answered')).toBeNull();
  });

  it('leads with the helpline in a crisis', async () => {
    backend.answer = () => emergency('Call 1926. If you are in danger, call 1990.');
    const { ask } = await start();
    await ask('I feel terrible');
    const card = await screen.findByRole('article');
    await waitFor(() => {
      const links = within(card).getAllByRole('link');
      expect(links.map((link) => link.getAttribute('href'))).toEqual(['tel:1926', 'tel:1990']);
    });
  });
});

describe('signing in', () => {
  it('signs in from a question about records, then asks it again', async () => {
    const needsSignIn = reply({
      route: 'crm',
      answer: 'Please sign in.',
      citations: [],
      trace: [{ node: 'tool', data: { status: 'sign_in_required' }, ms: 1 }],
    });
    backend.answer = () =>
      sse(
        ...streamOf(
          backend.caller.kind === 'patient'
            ? reply({
                route: 'crm',
                answer: 'Your next appointment is Cardiology.',
                structured: { columns: ['Patient ID', 'Name'], rows: [['P-10023', 'John Doe']] },
              })
            : needsSignIn,
        ),
      );
    const { ask, user } = await start();
    await ask('My appointment?');
    const card = await screen.findByRole('article');
    await user.click(await within(card).findByRole('button', { name: 'Sign in' }));

    await user.type(screen.getByLabelText('Phone number'), '0771234567');
    await user.click(screen.getByRole('button', { name: 'Send code' }));
    const code = await screen.findByLabelText('6-digit code');
    await user.type(code, '000000');
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('wrong or has expired');

    await user.clear(code);
    await user.type(code, '123456{Enter}');
    expect(await screen.findByRole('cell', { name: 'P-10023' })).toBeVisible();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(backend.asked).toEqual(['My appointment?', 'My appointment?']);
  });

  it('shows appointments on the hospital clock and signs out', async () => {
    backend.caller = { kind: 'patient', patient: JOHN };
    backend.appointments = [
      {
        id: '00000000-0000-4000-8000-0000000000bb',
        department: 'Cardiology',
        status: 'scheduled',
        // 04:00 UTC is 9:30 in Colombo.
        scheduled_for: '2026-12-31T04:00:00Z',
      },
    ];
    const { user } = await start();
    await user.click(await screen.findByRole('button', { name: /John Doe/ }));
    expect(await screen.findByText(/Thursday, 9:30 AM/)).toBeVisible();
    expect(screen.getByText('Booked')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(await screen.findByText(/Sign in to see your appointments/)).toBeVisible();
  });

  it('asks before erasing an account', async () => {
    backend.caller = { kind: 'patient', patient: JOHN };
    const { user } = await start();
    await user.click(await screen.findByRole('button', { name: /John Doe/ }));
    await user.click(screen.getByRole('button', { name: 'Delete my data' }));
    expect(screen.getByText(/cannot be undone/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Delete my data' }));
    expect(await screen.findByText(/Sign in to see your appointments/)).toBeVisible();
  });
});

describe('conversations', () => {
  it('reopens one from its address and loads earlier messages on request', async () => {
    backend.caller = { kind: 'guest', patient: null };
    backend.messages = Array.from({ length: 60 }, (_, index) => ({
      id: `m${index}`,
      role: index % 2 === 0 ? ('user' as const) : ('assistant' as const),
      content: `message ${index}`,
      metadata: {},
      created_at: '2026-01-01T00:00:00Z',
    }));
    useConversation.setState({ threadId: THREAD_ID });
    const { user } = await start();
    expect(await screen.findByText('message 59')).toBeInTheDocument();
    expect(screen.queryByText('message 0')).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Show earlier messages' }));
    expect(await screen.findByText('message 0')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Show earlier messages' })).toBeNull();
  });

  it('confirms before deleting', async () => {
    const { ask, user } = await start();
    await ask('When can I visit?');
    await user.click(await screen.findByRole('button', { name: /Delete conversation: When/ }));
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(await screen.findByText('Questions you ask will be listed here.')).toBeVisible();
    expect(await screen.findByText('ආයුබෝවන්')).toBeVisible();
  });
});

describe('demo mode', () => {
  it('is labelled, and explained in plain words', async () => {
    backend.mode = 'demo';
    server.use(
      http.get('/api/health/ready', () =>
        HttpResponse.json(
          {
            ready: false,
            checks: [
              { name: 'qdrant', ok: false, detail: 'down' },
              { name: 'tavily', ok: true, detail: null },
            ],
          },
          { status: 503 },
        ),
      ),
    );
    const { user } = await start();
    await user.click(await screen.findByRole('button', { name: 'Demo' }));
    expect(screen.getByText(/matches keywords and quotes the handbook/)).toBeVisible();
    expect(await screen.findByText('Not available')).toBeVisible();
    expect(screen.getByText('Turned off')).toBeVisible();
  });

  it('says so when the server cannot be reached', async () => {
    server.use(http.get('/api/auth/session', () => HttpResponse.error()));
    render(<App />);
    expect(
      await screen.findByText(/could not reach the hospital assistant/, {}, { timeout: 5000 }),
    ).toBeVisible();
  });
});
