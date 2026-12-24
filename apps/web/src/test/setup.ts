import '@testing-library/jest-dom/vitest';

import { cleanup } from '@testing-library/react';
import { afterAll, afterEach, beforeAll, beforeEach } from 'vitest';

import { useConversation } from '../state/conversation';
import { useDialogs } from '../state/dialogs';
import { backend, server } from './backend';

// jsdom has neither of these.
HTMLDialogElement.prototype.showModal = function showModal() {
  this.open = true;
};
HTMLDialogElement.prototype.close = function close() {
  this.open = false;
};
window.matchMedia = (query: string) => ({ matches: query === '(pointer: fine)' }) as MediaQueryList;

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' });
});
beforeEach(() => {
  backend.reset();
  window.history.replaceState(null, '', '/');
  useConversation.setState({ threadId: null, view: 0 });
  useDialogs.setState({ open: null, afterSignIn: null });
});
afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => {
  server.close();
});
