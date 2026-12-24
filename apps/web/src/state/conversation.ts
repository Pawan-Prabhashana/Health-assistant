// Which conversation is open, mirrored in the address bar so that a refresh and
// the back button both work.

import { create } from 'zustand';

interface Conversation {
  /** Changes when another conversation is opened, which resets the chat view. */
  view: number;
  /** Null until the first message of a new conversation is sent. */
  threadId: string | null;
  open: (threadId: string | null) => void;
  /** Give the conversation on screen its id without resetting the view. */
  attach: (threadId: string) => void;
}

function threadFromAddress(): string | null {
  return /^#\/c\/([0-9a-f-]{36})$/.exec(window.location.hash)?.[1] ?? null;
}

function address(threadId: string | null): string {
  return threadId === null ? window.location.pathname : `#/c/${threadId}`;
}

export const useConversation = create<Conversation>((set) => ({
  view: 0,
  threadId: threadFromAddress(),
  open: (threadId) => {
    window.history.pushState(null, '', address(threadId));
    set((state) => ({ threadId, view: state.view + 1 }));
  },
  attach: (threadId) => {
    window.history.replaceState(null, '', address(threadId));
    set({ threadId });
  },
}));

window.addEventListener('popstate', () => {
  useConversation.setState((state) => ({ threadId: threadFromAddress(), view: state.view + 1 }));
});
