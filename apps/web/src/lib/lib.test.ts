import { describe, expect, it } from 'vitest';

import { parseBlocks } from './blocks';
import { duration, shortDate, source } from './format';

describe('parseBlocks', () => {
  it('separates paragraphs and lists, and joins loose list items', () => {
    expect(parseBlocks('Steps:\n1. Wash\n\n2. Look\n\nDone\nnow\n- a')).toEqual([
      { kind: 'p', lines: ['Steps:'] },
      { kind: 'ol', lines: ['Wash', 'Look'] },
      { kind: 'p', lines: ['Done', 'now'] },
      { kind: 'ul', lines: ['a'] },
    ]);
  });
});

describe('format', () => {
  it('links only real web addresses', () => {
    expect(source('https://www.example.org/a')).toEqual({
      label: 'example.org',
      href: 'https://www.example.org/a',
    });
    expect(source('javascript:alert(1)').href).toBeNull();
    expect(source('Visiting Hours: ICU')).toEqual({ label: 'Visiting Hours: ICU', href: null });
  });

  it('shortens durations and dates', () => {
    expect([duration(0.2), duration(850), duration(1240)]).toEqual(['1 ms', '850 ms', '1.2 s']);
    const now = new Date(2026, 11, 24, 12);
    expect(shortDate(new Date(2026, 11, 24, 9, 5).toISOString(), now)).toBe('09:05');
    expect(shortDate(new Date(2026, 11, 1).toISOString(), now)).toBe('1 Dec');
  });
});
