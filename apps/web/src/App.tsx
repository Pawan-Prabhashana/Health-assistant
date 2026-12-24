import { QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';

import { Account } from './account/Account';
import { SignIn } from './account/SignIn';
import { createQueryClient, useCaller } from './api/queries';
import styles from './App.module.css';
import { Chat } from './chat/Chat';
import { explain } from './lib/errors';
import { About } from './shell/About';
import { ErrorBoundary } from './shell/ErrorBoundary';
import { Rail } from './shell/Rail';
import { TopBar } from './shell/TopBar';
import { useConversation } from './state/conversation';
import { useDialogs } from './state/dialogs';
import { Button } from './ui/Button';

export function App() {
  const [client] = useState(createQueryClient);
  return (
    <ErrorBoundary>
      <QueryClientProvider client={client}>
        <Shell />
      </QueryClientProvider>
    </ErrorBoundary>
  );
}

function Shell() {
  const [menuOpen, setMenuOpen] = useState(false);
  const caller = useCaller();
  const view = useConversation((state) => state.view);
  const dialog = useDialogs((state) => state.open);

  return (
    <div className={styles.app}>
      <Rail
        open={menuOpen}
        onClose={() => {
          setMenuOpen(false);
        }}
      />
      <div className={styles.main}>
        <TopBar
          onMenu={() => {
            setMenuOpen(true);
          }}
        />
        {caller.isError ? (
          <div className={styles.offline} role="alert">
            <p>{explain(caller.error)}</p>
            <Button look="quiet" onClick={() => void caller.refetch()}>
              Try again
            </Button>
          </div>
        ) : (
          caller.isSuccess && <Chat key={view} />
        )}
      </div>
      {dialog === 'sign-in' && <SignIn />}
      {dialog === 'account' && <Account />}
      {dialog === 'about' && <About />}
    </div>
  );
}
