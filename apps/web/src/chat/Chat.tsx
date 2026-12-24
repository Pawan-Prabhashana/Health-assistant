import { useState } from 'react';
import { useInfiniteQuery } from '@tanstack/react-query';

import { api } from '../api/client';
import { keys } from '../api/queries';
import { explain } from '../lib/errors';
import { useConversation } from '../state/conversation';
import { Button } from '../ui/Button';
import styles from './Chat.module.css';
import { Composer } from './Composer';
import { Conversation } from './Conversation';
import { useChat } from './useChat';
import { Welcome } from './Welcome';

const PAGE = 50;

/** One conversation: what was said before, what is being said now, and the composer. */
export function Chat() {
  // Fixed at mount. A new conversation gains an id later, and its turns are already here.
  const [openedId] = useState(() => useConversation.getState().threadId);
  const { turns, busy, ask, stop } = useChat();

  const history = useInfiniteQuery({
    queryKey: keys.history(openedId ?? ''),
    queryFn: ({ pageParam, signal }) => api.history(openedId ?? '', PAGE, pageParam, signal),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((sum, page) => sum + page.messages.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
    enabled: openedId !== null,
    // Always reload when reopened, because new turns are kept outside this query.
    gcTime: 0,
    staleTime: Infinity,
  });

  const earlier = [...(history.data?.pages ?? [])].reverse().flatMap((page) => page.messages);
  const send = (text: string): void => {
    void ask(text);
  };

  let content;
  if (history.isLoading) {
    content = (
      <p className={styles.notice} role="status">
        Opening conversation…
      </p>
    );
  } else if (history.isError) {
    content = (
      <div className={styles.notice} role="alert">
        <p>{explain(history.error)}</p>
        <Button look="quiet" onClick={() => void history.refetch()}>
          Try again
        </Button>
      </div>
    );
  } else if (earlier.length === 0 && turns.length === 0) {
    content = <Welcome onAsk={send} />;
  } else {
    content = (
      <Conversation
        history={earlier}
        turns={turns}
        onAsk={send}
        {...(history.hasNextPage
          ? { loadEarlier: () => void history.fetchNextPage(), loading: history.isFetchingNextPage }
          : {})}
      />
    );
  }

  return (
    <main className={styles.chat}>
      {content}
      <Composer busy={busy} onSend={send} onStop={stop} />
    </main>
  );
}
