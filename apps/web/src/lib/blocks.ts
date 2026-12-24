// Splits a reply into the small part of Markdown the assistant uses.

export type Block = { kind: 'p' | 'ol' | 'ul'; lines: string[] };

const NUMBERED = /^\s*\d+[.)]\s+/;
const BULLET = /^\s*[-*•]\s+/;

export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  // The block that the next line continues, if it is of the same kind.
  let open: Block | undefined;
  for (const raw of text.split('\n')) {
    const line = raw.replace(/^#{1,6}\s+/, '').trimEnd();
    if (line.trim() === '') {
      open = open?.kind === 'p' ? undefined : open;
      continue;
    }
    const kind = NUMBERED.test(line) ? 'ol' : BULLET.test(line) ? 'ul' : 'p';
    if (open?.kind !== kind) {
      open = { kind, lines: [] };
      blocks.push(open);
    }
    open.lines.push(line.replace(kind === 'ol' ? NUMBERED : kind === 'ul' ? BULLET : /^\s+/, ''));
  }
  return blocks;
}
