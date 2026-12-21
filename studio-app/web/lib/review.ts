// Reviewing suggested moments: the trimming and timeline rules, kept apart from the pages so they can be tested.
import {LONGEST, SHORTEST} from './clipper.ts';

export type Cut = {start: number; end: number};
export type State = 'new' | 'reviewing' | 'kept' | 'rejected';
export const STATES: [State, string][] = [['new', 'New'], ['reviewing', 'Reviewing'], ['kept', 'Kept'], ['rejected', 'Rejected']];
export const FRAME = 1 / 30;       // one frame of the exported clip
export const STEPS: [string, number][] = [['−1 s', -1], ['−0.1', -0.1], ['−1 frame', -FRAME], ['+1 frame', FRAME], ['+0.1', 0.1], ['+1 s', 1]];

const round = (t: number) => Math.round(t * 1000) / 1000;
export const within = (t: number, low: number, high: number) => Math.min(Math.max(t, low), Math.max(low, high));

/** Move one point. It stays inside the film and never crosses the other; length limits are reported, not forced. */
export function move(cut: Cut, edge: keyof Cut, to: number, duration: number): Cut {
  if (!Number.isFinite(to)) return cut;
  return edge === 'start' ? {start: round(within(to, 0, cut.end - FRAME)), end: cut.end}
    : {start: cut.start, end: round(within(to, cut.start + FRAME, duration))};
}

export const length = (cut: Cut) => round(cut.end - cut.start);

export function fault(cut: Cut): string {
  const s = length(cut);
  if (s < SHORTEST - 0.001) return `Too short to keep: at least ${SHORTEST} s`;
  return s > LONGEST + 0.001 ? `Too long to keep: ${LONGEST} s at most` : '';
}

/** The stretch of film the timeline shows: the suggested and the chosen passage, with room either side. */
export function view(suggested: Cut, cut: Cut, duration: number, room: number): Cut {
  return {start: Math.max(0, Math.floor(Math.min(suggested.start, cut.start) - room)),
    end: Math.min(duration, Math.ceil(Math.max(suggested.end, cut.end) + room))};
}

/** A few seconds either side of a cut point, to judge where it falls. */
export const around = (at: number, duration: number, seconds = 3): Cut => ({start: Math.max(0, at - seconds), end: Math.min(duration, at + seconds)});

export function timecode(t: number): string {
  const tenths = Math.round(Math.max(0, t) * 10), s = Math.floor(tenths / 10);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, two = (n: number) => String(n).padStart(2, '0');
  return `${h ? `${h}:${two(m)}` : m}:${two(s % 60)}.${tenths % 10}`;
}

export const counts = (moments: {status: string}[]) =>
  Object.fromEntries(STATES.map(([k]) => [k, moments.filter(m => m.status === k).length])) as Record<State, number>;
