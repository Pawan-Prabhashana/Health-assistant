import { Component, type ReactNode } from 'react';

import { Button } from '../ui/Button';
import styles from './ErrorBoundary.module.css';

/** Keeps a fault in the interface from leaving a patient with a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override render() {
    if (!this.state.failed) {
      return this.props.children;
    }
    return (
      <div className={styles.fallback} role="alert">
        <h1>This page stopped working</h1>
        <p>
          Reload to continue. Your conversations are saved. In an emergency, call{' '}
          <a href="tel:1990">1990</a>.
        </p>
        <Button
          onClick={() => {
            window.location.reload();
          }}
        >
          Reload
        </Button>
      </div>
    );
  }
}
