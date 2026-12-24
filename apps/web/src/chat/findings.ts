import type { TraceEntry } from '../api/types';
import { plural } from '../lib/format';

export const PLACES: Record<string, string | undefined> = {
  crm: 'Patient record',
  rag: 'Hospital handbook',
  web_search: 'Live web search',
  direct: 'No lookup needed',
};

/** Turn a trace entry into a short finding. */
export function finding({ node, data }: TraceEntry): string {
  switch (node) {
    case 'guardrail':
      return data.emergency === true
        ? 'Possible emergency'
        : data.in_scope === true
          ? 'Yes'
          : 'Off topic';
    case 'router':
      return data.stopped_early === true
        ? 'Not needed'
        : data.failed === true
          ? 'Failed, used the handbook'
          : (PLACES[String(data.route)] ?? 'Unknown');
    case 'cag':
      return typeof data.score === 'number' && data.score > 0
        ? `Closest is ${Math.min(100, Math.round(data.score * 100))}% similar`
        : 'Nothing saved';
    case 'memory_recall':
      return data.messages === 0 ? 'Nothing yet' : plural(Number(data.messages), 'message');
    case 'patient_lookup':
      return data.signed_in === true ? 'Signed-in patient' : 'Guest';
    default:
      return '';
  }
}
