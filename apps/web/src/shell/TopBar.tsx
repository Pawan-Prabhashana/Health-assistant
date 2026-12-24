import { useConfig } from '../api/queries';
import { useDialogs } from '../state/dialogs';
import { Icon } from '../ui/Icon';
import { Brand } from './Brand';
import styles from './TopBar.module.css';

export function TopBar({ onMenu }: { onMenu: () => void }) {
  const { data: config } = useConfig();
  const show = useDialogs((state) => state.show);

  return (
    <header className={styles.bar}>
      <button type="button" className={styles.menu} aria-label="Open menu" onClick={onMenu}>
        <Icon name="menu" />
      </button>
      <span className={styles.brand}>
        <Brand />
      </span>
      <span className={styles.hospital}>{config?.hospital_name}</span>
      {config?.assistant_mode === 'demo' && (
        <button
          type="button"
          className={styles.demo}
          onClick={() => {
            show('about');
          }}
        >
          Demo
        </button>
      )}
      <a className={styles.emergency} href="tel:1990">
        <Icon name="phone" size={18} />
        <span>
          <span className={styles.wide}>Emergency: </span>call 1990
        </span>
      </a>
    </header>
  );
}
