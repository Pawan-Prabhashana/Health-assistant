export function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? '' : 's'}`;
}

export function duration(ms: number): string {
  return ms < 1000 ? `${Math.max(1, Math.round(ms))} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** "14:05" today, "Tue" this week, "12 Dec" before that. */
export function shortDate(iso: string, now = new Date()): string {
  const date = new Date(iso);
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  }
  const days = (now.getTime() - date.getTime()) / 86_400_000;
  return days < 6
    ? date.toLocaleDateString('en-GB', { weekday: 'short' })
    : date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}

/** Appointment times are shown on the hospital's clock, wherever the reader is. */
export function appointmentDate(
  iso: string,
  timeZone: string,
): { day: string; month: string; when: string } {
  const date = new Date(iso);
  const part = (options: Intl.DateTimeFormatOptions, locale = 'en-GB'): string =>
    date.toLocaleString(locale, { timeZone, ...options });
  return {
    day: part({ day: 'numeric' }),
    month: part({ month: 'short' }),
    when: `${part({ weekday: 'long' })}, ${part({ hour: 'numeric', minute: '2-digit', hour12: true }, 'en-US')}`,
  };
}

/** A web source becomes a link named after its site. A handbook source is shown as is. */
export function source(citation: string): { label: string; href: string | null } {
  if (/^https?:\/\//i.test(citation)) {
    try {
      return { label: new URL(citation).hostname.replace(/^www\./, ''), href: citation };
    } catch {
      return { label: citation, href: null };
    }
  }
  return { label: citation, href: null };
}
