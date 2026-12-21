// A passage is chosen by its first and last sentence in the transcript.
export type Sentence = {start: number; end: number; text: string};
export type Passage = {from: number; to: number; title: string; headline: string};

export const MIN_SECONDS = 5, MAX_SECONDS = 90, MOST = 10;

// Tapping a second sentence finishes the passage; the two may be tapped in either order.
export const span = (first: number, second: number): [number, number] => [Math.min(first, second), Math.max(first, second)];

export const seconds = (lines: Sentence[], p: {from: number; to: number}) => lines[p.to].end - lines[p.from].start;

export function problem(lines: Sentence[], p: {from: number; to: number}): string {
  const s = seconds(lines, p);
  if (s < MIN_SECONDS) return `${s.toFixed(0)} s is too short: add a sentence`;
  return s > MAX_SECONDS ? `${s.toFixed(0)} s is too long: ${MAX_SECONDS} s at most` : '';
}

// The longest stretch with nobody talking inside a passage, worth knowing about before it is made.
export const silence = (lines: Sentence[], p: {from: number; to: number}) =>
  Math.max(0, ...lines.slice(p.from + 1, p.to + 1).map((l, i) => l.start - lines[p.from + i].end));

export const request = (lines: Sentence[], list: Passage[]) =>
  list.map(p => ({start: lines[p.from].start, end: lines[p.to].end, title: p.title.trim(), headline: p.headline.trim()}));
