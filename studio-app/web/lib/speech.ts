// Helpers for the subtitle review page. Times are seconds of the source file everywhere, as the server keeps them.

export type Word = {id: string; text: string; start: number; end: number; confidence: number | null; speaker?: string | null; edited?: boolean};
export type Cue = {id: string; start: number; end: number; words: string[]; text: string; unaligned: boolean};

/** The word being said at time `t`: the last word that has started and not yet ended, or null in a gap. */
export function wordAt(words: Word[], t: number): Word | null {
  let found: Word | null = null;
  for (const w of words) if (w.start <= t && t < w.end) found = w;
  return found;
}

/** The cue on screen at `t`, if any. */
export function cueAt(cues: Cue[], t: number): Cue | null {
  return cues.find(c => c.start <= t && t < c.end) ?? null;
}

/** How a state is said to the owner. */
export const STATE_TEXT: Record<string, string> = {
  disabled: 'Subtitles are off for this clip.',
  unverified: 'These subtitles use words as first heard, and nobody has checked them. Make checked subtitles below.',
  pending: 'The clip’s speech is being heard.',
  review: 'Waiting for your review. Nothing is shown on the video until you approve.',
  approved: 'Approved. These are the subtitles on the video.',
  failed: 'The speech could not be heard. Hear it again, or turn subtitles off for this clip.',
  stale: 'The clip now reaches outside the part these subtitles were made for. Make them again.',
};

export const seconds = (t: number) => `${t.toFixed(2)} s`;
