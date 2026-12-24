import { useQuery } from '@tanstack/react-query';

import { api } from '../api/client';
import { keys, useConfig } from '../api/queries';
import type { Check, Config } from '../api/types';
import { useDialogs } from '../state/dialogs';
import { useTheme, type Theme } from '../state/theme';
import { Dialog } from '../ui/Dialog';
import styles from './About.module.css';

const SERVICES: Record<string, string> = {
  postgres: 'Records and conversations',
  qdrant: 'Hospital handbook search',
  llm: 'Language model',
  tavily: 'Live web search',
  sign_in: 'Sign-in codes',
};

const THEMES: { value: Theme; label: string }[] = [
  { value: 'system', label: 'Same as device' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
];

function status(check: Check, config: Config | undefined): string {
  if (check.name === 'tavily' && config?.features.web_search === false) {
    return 'Turned off';
  }
  if (check.name === 'llm' && config?.assistant_mode === 'demo') {
    return 'Demo';
  }
  return check.ok ? 'Working' : 'Not available';
}

export function About() {
  const close = useDialogs((state) => state.close);
  const { theme, setTheme } = useTheme();
  const { data: config } = useConfig();
  const readiness = useQuery({
    queryKey: keys.readiness,
    queryFn: ({ signal }) => api.readiness(signal),
    staleTime: 0,
  });

  return (
    <Dialog title="About this assistant" onClose={close}>
      <div className={styles.about}>
        <p>
          Sahana answers questions about {config?.hospital_name ?? 'the hospital'} from its handbook
          and shows signed-in patients their own appointments. It is not a doctor and can make
          mistakes. Your record is read directly from the hospital system and is never sent to an AI
          model.
        </p>
        {config?.assistant_mode === 'demo' && (
          <p className={styles.demo}>
            This is demo mode. Instead of an AI model, it matches keywords and quotes the handbook.
            Add model keys to the server to turn on real conversation.
          </p>
        )}
        <fieldset className={styles.themes}>
          <legend>Appearance</legend>
          {THEMES.map(({ value, label }) => (
            <label key={value}>
              <input
                type="radio"
                name="theme"
                checked={theme === value}
                onChange={() => {
                  setTheme(value);
                }}
              />
              {label}
            </label>
          ))}
        </fieldset>
        <section>
          <h3>Service status</h3>
          {readiness.isError ? (
            <p role="alert">The server is not responding.</p>
          ) : (
            <ul className={styles.services}>
              {readiness.data?.checks?.map((check) => (
                <li key={check.name}>
                  <span>{SERVICES[check.name] ?? check.name}</span>
                  <strong data-ok={check.ok}>{status(check, config)}</strong>
                </li>
              ))}
            </ul>
          )}
        </section>
        <p className={styles.version}>Version {config?.version}</p>
      </div>
    </Dialog>
  );
}
