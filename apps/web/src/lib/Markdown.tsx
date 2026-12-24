// Renders the small part of Markdown the assistant uses: paragraphs, lists, and
// bold. Everything becomes a React text node, so a reply can never inject HTML.

import { Fragment } from 'react';

import { parseBlocks } from './blocks';

function Inline({ text }: { text: string }) {
  return text
    .split(/(\*\*[^*]+\*\*)/)
    .map((part, index) =>
      part.startsWith('**') && part.length > 4 ? (
        <strong key={index}>{part.slice(2, -2)}</strong>
      ) : (
        <Fragment key={index}>{part}</Fragment>
      ),
    );
}

export function Markdown({ text }: { text: string }) {
  return parseBlocks(text).map((block, index) => {
    if (block.kind === 'p') {
      return (
        <p key={index}>
          <Inline text={block.lines.join(' ')} />
        </p>
      );
    }
    const List = block.kind;
    return (
      <List key={index}>
        {block.lines.map((line, item) => (
          <li key={item}>
            <Inline text={line} />
          </li>
        ))}
      </List>
    );
  });
}
