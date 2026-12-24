import { useEffect, useLayoutEffect, useRef } from 'react';

import type { ChatMessage } from '../api/types';
import { Button } from '../ui/Button';
import styles from './Conversation.module.css';
import { Reply } from './Reply';
import { fromMessage, fromTurn } from './replyView';
import type { Turn } from './useChat';

const WAITING = {
  crm: 'Opening your record',
  rag: 'Reading the hospital handbook',
  web_search: 'Looking for current information',
  direct: 'Writing a reply',
} as const;

interface Props {
  history: ChatMessage[];
  turns: Turn[];
  onAsk: (question: string) => void;
  loadEarlier?: () => void;
  loading?: boolean;
}

export function Conversation({ history, turns, onAsk, loadEarlier, loading = false }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const latest = turns.at(-1);

  // Follow the reply as it grows, unless the reader has scrolled up.
  useLayoutEffect(() => {
    if (following.current && scroller.current !== null) {
      scroller.current.scrollTop = scroller.current.scrollHeight;
    }
  }, [turns, history.length]);

  useEffect(() => {
    following.current = true;
  }, [turns.length]);

  return (
    <div
      ref={scroller}
      className={styles.scroll}
      onScroll={(event) => {
        const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
        following.current = scrollHeight - scrollTop - clientHeight < 80;
      }}
    >
      <div className={styles.column}>
        {loadEarlier !== undefined && (
          <Button
            look="quiet"
            disabled={loading}
            onClick={() => {
              following.current = false;
              loadEarlier();
            }}
          >
            {loading ? 'Loading…' : 'Show earlier messages'}
          </Button>
        )}

        {history.map((message) =>
          message.role === 'user' ? (
            <Question key={message.id} text={message.content} />
          ) : (
            <Reply key={message.id} view={fromMessage(message)} />
          ),
        )}

        {turns.map((turn) => (
          <div key={turn.id} className={styles.turn}>
            <Question text={turn.question} />
            {turn.status === 'thinking' ? (
              <p className={styles.waiting}>
                <span className={styles.dots} aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
                {turn.route === null ? 'Checking your question' : WAITING[turn.route]}
              </p>
            ) : turn.status === 'failed' ? (
              <div className={styles.failed} role="alert">
                <p>{turn.problem}</p>
                <Button
                  look="quiet"
                  onClick={() => {
                    onAsk(turn.question);
                  }}
                >
                  Try again
                </Button>
              </div>
            ) : (
              <Reply
                view={fromTurn(turn)}
                writing={turn.status === 'writing'}
                onAskAgain={() => {
                  onAsk(turn.question);
                }}
              />
            )}
          </div>
        ))}
      </div>
      {/* Announce the finished answer once, not every word as it streams in. */}
      <p className="visually-hidden" role="status">
        {latest?.status === 'done' ? latest.text : ''}
      </p>
    </div>
  );
}

function Question({ text }: { text: string }) {
  return (
    <p className={styles.question}>
      <span className="visually-hidden">You asked: </span>
      {text}
    </p>
  );
}
