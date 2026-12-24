import type { TraceEntry } from '../api/types';
import { duration, plural } from '../lib/format';
import { Icon } from '../ui/Icon';
import { finding, PLACES } from './findings';
import styles from './HowAnswered.module.css';

const PARALLEL = [
  { node: 'guardrail', name: 'Is it safe and on topic?' },
  { node: 'router', name: 'Where is the answer?' },
  { node: 'cag', name: 'Answered before?' },
  { node: 'memory_recall', name: 'What was said earlier?' },
  { node: 'patient_lookup', name: 'Who is asking?' },
] as const;

const OUTCOMES: Record<string, string> = {
  emergency: 'It might be an emergency, so the reply was a fixed safety message.',
  out_of_scope: 'It was not about the hospital, so nothing was looked up.',
  cache_hit: 'The same question had a saved answer, so no model wrote a new one.',
};

function outcome(trace: TraceEntry[]): string | null {
  const decision = trace.find((item) => item.node === 'decide')?.data;
  const fixed = OUTCOMES[String(decision?.verdict)];
  const tool = trace.find((item) => item.node === 'tool');
  const place = PLACES[String(tool?.data.route ?? decision?.route)];
  if (fixed !== undefined || place === undefined) {
    return fixed ?? null;
  }
  const ms = tool?.ms;
  return `The answer came from: ${place.toLowerCase()}${ms ? `, searched in ${duration(ms)}` : ''}.`;
}

/** Shows the five checks that ran side by side, then what they led to. */
export function HowAnswered({ trace, totalMs }: { trace: TraceEntry[]; totalMs: number | null }) {
  const steps = PARALLEL.flatMap(({ node, name }) => {
    const entry = trace.find((item) => item.node === node);
    return entry === undefined ? [] : [{ name, entry, ms: entry.ms ?? 0 }];
  });
  const longest = Math.max(1, ...steps.map((step) => step.ms));
  const result = outcome(trace);

  return (
    <details className={styles.details}>
      <summary>
        How this was answered
        <Icon name="chevron" size={18} />
      </summary>
      <p className={styles.lead}>
        {plural(steps.length, 'check')} ran at the same time
        {totalMs !== null && `, and the whole answer took ${duration(totalMs)}`}.
      </p>
      <table className={styles.steps}>
        <tbody>
          {steps.map(({ name, entry, ms }) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{finding(entry)}</td>
              <td className={styles.time}>
                <span className={styles.bar} aria-hidden="true">
                  <i style={{ width: `${Math.max(2, (ms / longest) * 100)}%` }} />
                </span>
                <span className={styles.amount}>{duration(ms)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {result !== null && <p className={styles.lead}>{result}</p>}
    </details>
  );
}
