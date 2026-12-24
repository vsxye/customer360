// Safe structured markdown parsing for assistant replies (headings, bullets, bold, inline code).
const atomic = /\d|[•%₹$€£]|\b(?:not|never|no|cannot|approved?|eligible|denied|declined|risk|warning|unavailable|incomplete|unverified|unknown)\b/i;

function fragments(text: string): string[] {
  if (text.length > 1600) return [text];
  const chunks = text.split(/(?<=[.!?])(?=\s)/u).flatMap((sentence) => {
    if (atomic.test(sentence)) return [sentence];
    return (sentence.match(/\s*\S+\s*|\s+/gu) || [sentence]).flatMap((word) =>
      /^[a-zA-Z]{4,}[,.?!]?\s*$/.test(word) ? word.match(/[\s\S]{1,3}/gu) || [word] : [word],
    );
  });
  return chunks.length > 140 ? [text] : chunks;
}

export type ReplyBlock = {
  heading: string;
  chunks: string[];
  bullets: string[];
  divider?: boolean;
};

export function replyParts(text: string): ReplyBlock[] {
  return text.split(/\n\n+/).map((raw) => {
    const trimmed = raw.trim();
    if (trimmed === '---') {
      return { heading: '', chunks: [], bullets: [], divider: true };
    }
    const section = /^(Descriptive analysis|Prescriptive next steps)\.\s*/.exec(trimmed);
    if (section) {
      return {
        heading: section[1] === 'Descriptive analysis' ? 'What the data shows' : 'What to check next',
        chunks: fragments(trimmed.slice(section[0].length)),
        bullets: [],
      };
    }
    const lines = trimmed.split('\n');
    let heading = '';
    let rest = lines;
    const hMatch = /^#{1,4}\s+(.+)$/.exec(lines[0] || '');
    if (hMatch) {
      heading = hMatch[1].trim();
      rest = lines.slice(1);
    }
    const bullets: string[] = [];
    const bodyLines: string[] = [];
    for (const line of rest) {
      const bm = /^\s*[-*•]\s+(.+)$/.exec(line);
      if (bm) bullets.push(bm[1].trim());
      else if (line.trim()) bodyLines.push(line.trim());
    }
    const bodyText = bodyLines.join(' ');
    return {
      heading,
      chunks: bodyText ? fragments(bodyText) : [],
      bullets,
    };
  });
}
