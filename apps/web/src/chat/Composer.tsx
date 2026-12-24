import { useEffect, useRef, useState } from 'react';

import { Icon } from '../ui/Icon';
import styles from './Composer.module.css';

const MAX_LENGTH = 2000;

interface Props {
  busy: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
}

export function Composer({ busy, onSend, onStop }: Props) {
  const [text, setText] = useState('');
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    // On a phone, focusing would open the keyboard over the page.
    if (window.matchMedia('(pointer: fine)').matches) {
      input.current?.focus();
    }
  }, []);

  useEffect(() => {
    const element = input.current;
    if (element !== null) {
      element.style.height = 'auto';
      element.style.height = `${element.scrollHeight}px`;
    }
  }, [text]);

  const submit = (): void => {
    if (!busy && text.trim() !== '') {
      onSend(text);
      setText('');
    }
  };

  return (
    <form
      className={styles.composer}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className={styles.box}>
        <textarea
          ref={input}
          rows={1}
          value={text}
          maxLength={MAX_LENGTH}
          aria-label="Your question"
          placeholder="Ask a question"
          onChange={(event) => {
            setText(event.target.value);
          }}
          onKeyDown={(event) => {
            // isComposing: Enter also confirms a word in Sinhala and Tamil keyboards.
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
        />
        {busy ? (
          <button type="button" className={styles.action} aria-label="Stop" onClick={onStop}>
            <span className={styles.stop} />
          </button>
        ) : (
          <button
            type="submit"
            className={styles.action}
            aria-label="Send"
            disabled={text.trim() === ''}
          >
            <Icon name="send" />
          </button>
        )}
      </div>
      <p className={styles.note}>
        {text.length > MAX_LENGTH - 200
          ? `${text.length} of ${MAX_LENGTH} characters`
          : 'General information, not medical advice.'}
      </p>
    </form>
  );
}
