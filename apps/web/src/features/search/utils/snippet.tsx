const START = "\ue000";
const END = "\ue001";

/** The parts of a snippet from the API, with the words that matched marked. */
export function splitSnippet(snippet: string): { text: string; match: boolean }[] {
  const parts: { text: string; match: boolean }[] = [];
  for (const piece of snippet.split(START)) {
    const [inside, after] = piece.includes(END) ? piece.split(END, 2) : [null, piece];
    if (inside) parts.push({ text: inside, match: true });
    if (after) parts.push({ text: after, match: false });
  }
  return parts;
}

export function Snippet({ text }: { text: string }) {
  return (
    <>
      {splitSnippet(text).map((part, index) =>
        part.match ? (
          <mark
            key={index}
            className="rounded-xs bg-yellow-200/70 text-inherit dark:bg-yellow-500/30"
          >
            {part.text}
          </mark>
        ) : (
          <span key={index}>{part.text}</span>
        ),
      )}
    </>
  );
}
