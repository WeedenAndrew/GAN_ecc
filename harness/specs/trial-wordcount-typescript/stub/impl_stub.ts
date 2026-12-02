// Deliberately leaves case unchanged so the stub exercises a behaviour failure.
export function countWords(text: string): Map<string, number> {
  const counts = new Map<string, number>();
  for (const raw of text.split(/\s+/u)) {
    const word = raw.replace(/^[.,!?;:"'()]+|[.,!?;:"'()]+$/gu, '');
    if (word) counts.set(word, (counts.get(word) ?? 0) + 1);
  }
  return counts;
}
