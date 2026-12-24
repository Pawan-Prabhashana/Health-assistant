import { source } from '../lib/format';
import { Markdown } from '../lib/Markdown';
import { useDialogs } from '../state/dialogs';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';
import { HowAnswered } from './HowAnswered';
import styles from './Reply.module.css';
import type { ReplyView } from './replyView';

interface Props {
  view: ReplyView;
  writing?: boolean;
  onAskAgain?: () => void;
}

export function Reply({ view, writing = false, onAskAgain }: Props) {
  const show = useDialogs((state) => state.show);

  return (
    <article className={styles.reply} data-tone={tone(view)}>
      <span className="visually-hidden">Sahana replied: </span>
      <div className={styles.text} data-writing={writing}>
        <Markdown text={view.text} />
      </div>

      {view.verdict === 'emergency' && <EmergencyNumbers text={view.text} />}
      {view.table !== null && <Record columns={view.table.columns} rows={view.table.rows} />}
      {view.needsSignIn && (
        <Button
          onClick={() => {
            show('sign-in', onAskAgain);
          }}
        >
          Sign in
        </Button>
      )}
      {view.stopped && <p className={styles.stopped}>You stopped this answer.</p>}
      {view.citations.length > 0 && <Sources citations={view.citations} />}
      {view.trace.length > 0 && view.verdict !== 'emergency' && (
        <HowAnswered trace={view.trace} totalMs={view.latencyMs} />
      )}
    </article>
  );
}

/** Someone in distress gets a calm card that leads with the helpline, not an alarm. */
function tone({ verdict, text }: ReplyView): 'emergency' | 'crisis' | undefined {
  if (verdict !== 'emergency') {
    return undefined;
  }
  return text.includes('1926') ? 'crisis' : 'emergency';
}

function EmergencyNumbers({ text }: { text: string }) {
  const numbers = [
    { number: '1990', name: 'Ambulance' },
    { number: '1926', name: 'Mental health helpline' },
  ].filter(({ number }) => text.includes(number));
  // Lead with the number the message leads with.
  numbers.sort((a, b) => text.indexOf(a.number) - text.indexOf(b.number));
  return (
    <div className={styles.numbers}>
      {numbers.map(({ number, name }) => (
        <a key={number} href={`tel:${number}`}>
          <Icon name="phone" />
          <span>
            Call <strong>{number}</strong>
          </span>
          <span>{name}</span>
        </a>
      ))}
    </div>
  );
}

function Record({ columns, rows }: { columns: string[]; rows: string[][] }) {
  return (
    <div className={styles.record}>
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[0]}>
              {row.map((cell, index) => (
                <td key={columns[index]} data-label={columns[index]}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Sources({ citations }: { citations: string[] }) {
  return (
    <ul className={styles.sources} aria-label="Sources">
      {citations.map((citation) => {
        const { label, href } = source(citation);
        return (
          <li key={citation} title={citation}>
            <Icon name={href === null ? 'handbook' : 'web'} size={18} />
            {href === null ? (
              label
            ) : (
              <a href={href} target="_blank" rel="noreferrer">
                {label}
              </a>
            )}
          </li>
        );
      })}
    </ul>
  );
}
