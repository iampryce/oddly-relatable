// The Movie & Entertainment Clipper's small rules, kept apart from the pages so they can be tested.
export type Moment = {id: string; start: number; end: number; kind: string; title: string; description: string; reason: string;
  transcript: string; source: string; status: string; story_id: number | null; caption?: string};

export const BANDS: [string, string, number, number][] = [['all', 'Any length', 0, 90], ['15', '15–30 s', 15, 30],
  ['30', '30–45 s', 30, 45], ['45', '45–60 s', 45, 60], ['60', '60–90 s', 60, 90]];
export const SHORTEST = 5, LONGEST = 90;

export const inBand = (moments: Moment[], shortest: number, longest: number, kind: string) =>
  moments.filter(m => { const s = m.end - m.start; return s >= shortest - 0.5 && s <= longest + 0.5 && (!kind || m.kind === kind); });

export function problem(start: number, end: number, duration: number): string {
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end > duration + 0.5) return 'Choose times inside the video';
  const s = end - start;
  if (s < SHORTEST) return `Too short: at least ${SHORTEST} s`;
  return s > LONGEST ? `Too long: ${LONGEST} s at most` : '';
}

export function stamp(t: number): string {
  const s = Math.floor(t), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = (n: number) => String(n).padStart(2, '0');
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
}
