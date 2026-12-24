// A sentence with amounts, a date, a decision qualifier, or a risk warning
// appears as a whole. Never expose an unfinished figure or provisional verdict.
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

export function replyParts(text: string) {
  return text.split(/\n\n+/).map((body) => {
    const section = /^(Descriptive analysis|Prescriptive next steps)\.\s*/.exec(body);
    const heading = !section ? '' : section[1] === 'Descriptive analysis' ? 'What the data shows' : 'What to check next';
    return { heading, chunks: fragments(body.slice(section?.[0].length ?? 0)) };
  });
}
