import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { api } from '../api/client';
import { keys, useCaller, useThreads } from '../api/queries';
import type { Thread } from '../api/types';
import { shortDate } from '../lib/format';
import { useConversation } from '../state/conversation';
import { useDialogs } from '../state/dialogs';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';
import { Brand } from './Brand';
import styles from './Rail.module.css';

/** The side panel: past conversations, and who is signed in. */
export function Rail({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: caller } = useCaller();
  const known = caller !== undefined && caller.kind !== 'none';
  const threads = useThreads(known);
  const { threadId, open: openThread } = useConversation();
  const show = useDialogs((state) => state.show);

  const go = (id: string | null): void => {
    openThread(id);
    onClose();
  };

  return (
    <>
      <div className={styles.backdrop} data-open={open} onClick={onClose} />
      <aside className={styles.rail} data-open={open} aria-label="Conversations">
        <div className={styles.top}>
          <Brand />
          <button type="button" className={styles.close} aria-label="Close menu" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>
        <Button
          look="quiet"
          onClick={() => {
            go(null);
          }}
        >
          <Icon name="plus" size={20} />
          New conversation
        </Button>

        <div className={styles.list}>
          {threads.isError ? (
            <p>
              Your conversations could not be loaded.{' '}
              <button type="button" className={styles.link} onClick={() => void threads.refetch()}>
                Try again
              </button>
            </p>
          ) : (threads.data ?? []).length === 0 ? (
            <p>Questions you ask will be listed here.</p>
          ) : (
            <ul>
              {threads.data?.map((thread) => (
                <ThreadRow
                  key={thread.id}
                  thread={thread}
                  current={thread.id === threadId}
                  onOpen={() => {
                    go(thread.id);
                  }}
                  onDeleted={() => {
                    if (thread.id === useConversation.getState().threadId) {
                      openThread(null);
                    }
                  }}
                />
              ))}
            </ul>
          )}
        </div>

        <div className={styles.bottom}>
          {caller?.patient ? (
            <button
              type="button"
              className={styles.account}
              onClick={() => {
                show('account');
              }}
            >
              <Icon name="person" />
              <span>
                <strong>{caller.patient.full_name}</strong>
                <small>Your details and appointments</small>
              </span>
            </button>
          ) : (
            <>
              <p>Sign in to see your appointments and keep your conversations.</p>
              <Button
                onClick={() => {
                  show('sign-in');
                }}
              >
                Sign in
              </Button>
            </>
          )}
          <button
            type="button"
            className={styles.link}
            onClick={() => {
              show('about');
            }}
          >
            About this assistant
          </button>
        </div>
      </aside>
    </>
  );
}

interface RowProps {
  thread: Thread;
  current: boolean;
  onOpen: () => void;
  onDeleted: () => void;
}

function ThreadRow({ thread, current, onOpen, onDeleted }: RowProps) {
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const remove = useMutation({
    mutationFn: () => api.deleteThread(thread.id),
    onSuccess: () => {
      onDeleted();
      return client.invalidateQueries({ queryKey: keys.threads });
    },
  });

  if (confirming) {
    return (
      <li className={styles.confirm}>
        <span>
          {remove.isError ? 'It was not deleted. Try again?' : 'Delete this conversation?'}
        </span>
        <button
          type="button"
          autoFocus
          disabled={remove.isPending}
          onClick={() => {
            remove.mutate();
          }}
        >
          Delete
        </button>
        <button
          type="button"
          onClick={() => {
            setConfirming(false);
          }}
        >
          Keep
        </button>
      </li>
    );
  }
  return (
    <li className={styles.row} data-current={current}>
      <button
        type="button"
        className={styles.open}
        aria-current={current ? 'page' : undefined}
        onClick={onOpen}
      >
        <span>{thread.title}</span>
        <time dateTime={thread.updated_at}>{shortDate(thread.updated_at)}</time>
      </button>
      <button
        type="button"
        className={styles.remove}
        aria-label={`Delete conversation: ${thread.title}`}
        onClick={() => {
          setConfirming(true);
        }}
      >
        <Icon name="trash" size={18} />
      </button>
    </li>
  );
}
