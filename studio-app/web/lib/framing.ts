// Helpers for the framing review: where the crop sits in a shot, and what to tell the owner about it.
export type Shot = {start: number; end: number; keys: [number, number][]; manual: boolean; faces: number; fit: number; clipped: number; action: boolean; note: string};

/** Where the crop centre is (0 left … 1 right) at a time, between a shot's points. */
export function centreAt(shot: Pick<Shot, 'keys'>, at: number): number {
  const k = shot.keys;
  if (!k.length) return 0.5;
  if (at <= k[0][0]) return k[0][1];
  for (let i = 1; i < k.length; i++) {
    if (at <= k[i][0]) {
      const [t0, c0] = k[i - 1], [t1, c1] = k[i];
      return t1 === t0 ? c1 : c0 + (c1 - c0) * (at - t0) / (t1 - t0);
    }
  }
  return k[k.length - 1][1];
}

/** True when the crop stays put for the whole shot. */
export const isHeld = (s: Pick<Shot, 'keys'>) => s.keys.every(([, c]) => Math.abs(c - s.keys[0][1]) < 0.01);

/** Plain words about a shot, or an empty string when there is nothing to warn about. */
export function warning(s: Shot): string {
  if (s.faces > 0 && s.fit < 0.6) return `Only ${Math.round(s.fit * 100)}% of the faces fit whole in the square.`;
  if (s.clipped > 0) return `A face is cut by the edge in ${s.clipped} of the pictures looked at.`;
  return '';
}

export const STATE_TEXT: Record<string, string> = {
  none: 'No framing has been worked out yet. The video is cropped from the middle, or follows the face, as before.',
  proposed: 'A framing is proposed. Look at each shot, change what is wrong, then approve it. A video cannot be rendered until you do.',
  approved: 'This framing is approved. The render will use it.',
  stale: 'The clip now reaches outside the part that was framed. Work out its framing again.',
};

export const clock = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
