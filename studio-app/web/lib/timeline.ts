// Edits to the video editor's timeline. A clip is a window (in..out, seconds) into a stored file; these only move the
// window, never the file. The server checks every saved timeline again (api/oddstudio/timeline.py).

export type Clip = {id: string; asset_id: number; in: number; out: number; scene: number | null; focus?: number;
  transition?: 'cut' | 'fade'; sfx_asset_id?: number | null; fit?: Fit | 'auto' | null;
  text?: string; sound?: boolean; track?: number[][];
  // The owner's own subtitle lines, timed in seconds of the file; null or absent: the words as heard.
  subs?: {start: number; end: number; text: string; words?: {word: string; start: number; end: number}[]}[] | null;
  // Where the speech review stands for this clip; set by the server, sent back untouched.
  subtitles?: {state: 'off' | 'pending' | 'review' | 'approved'; transcript_id?: number; window?: number[]}};
// crop: full screen. blur: the whole picture over a blurred copy of itself.
export type Fit = 'crop' | 'blur';
type Style = {font?: string; size?: number; color?: string; highlight?: string; position?: number};
export type Doc = {clips: Clip[]; muted: number[]; fit?: Fit | null; captions?: boolean | null;
  look?: {top?: Style; subtitles?: Style; headline?: Style; volume?: number}; hook?: string;
  // Set by the connector's caption tools; the editor sends them back untouched.
  headline?: {start?: number; end?: number; style?: Style} | null; caption_words?: number | null; intro_text?: string | null;
  outro_text?: string | null};

export const MIN = 0.2;
export const STILL = 60;          // a picture has no length of its own
const FPS = 30;
const round = (n: number) => Math.round(n * 1000) / 1000;

export const length = (c: Clip) => Math.round((c.out - c.in) * FPS) / FPS;

/** Where each clip starts on the finished video, and how long the video is. */
export function positions(clips: Clip[]) {
  let t = 0;
  const starts = clips.map(c => { const at = t; t += length(c); return at; });
  return {starts, total: t};
}

/** Set a clip's window, kept inside its file and never shorter than MIN. */
export function trim(clips: Clip[], id: string, edge: 'in' | 'out', value: number, duration?: number | null): Clip[] {
  const longest = duration || STILL;
  return clips.map(c => c.id !== id || !Number.isFinite(value) ? c
    : edge === 'in' ? {...c, in: round(Math.min(Math.max(value, 0), c.out - MIN))}
    : {...c, out: round(Math.max(Math.min(value, longest), c.in + MIN))});
}

export function freeId(clips: Clip[]): string {
  let n = clips.length + 1;
  while (clips.some(c => c.id === `c${n}`)) n++;
  return `c${n}`;
}

/** Cut one clip in two at a time inside its file. Returns the same list when the cut is too close to an end. */
export function split(clips: Clip[], id: string, at: number): Clip[] {
  const i = clips.findIndex(c => c.id === id);
  const c = clips[i];
  if (!c || at - c.in < MIN || c.out - at < MIN) return clips;
  return [...clips.slice(0, i), {...c, out: round(at), transition: 'cut'}, {...c, id: freeId(clips), in: round(at), sfx_asset_id: null}, ...clips.slice(i + 1)];
}

export function move(clips: Clip[], id: string, to: number): Clip[] {
  const from = clips.findIndex(c => c.id === id);
  if (from < 0) return clips;
  const list = [...clips];
  const [c] = list.splice(from, 1);
  list.splice(Math.min(Math.max(to, 0), list.length), 0, c);
  return list;
}

/** Delete a clip. When it was the only one for its scene, that scene's narration line is left out too (it can be put back). */
export function remove(doc: Doc, id: string): Doc {
  const gone = doc.clips.find(c => c.id === id);
  const clips = doc.clips.filter(c => c.id !== id);
  const orphaned = gone && gone.scene !== null && !clips.some(c => c.scene === gone.scene) && !doc.muted.includes(gone.scene);
  return {...doc, clips, muted: orphaned ? [...doc.muted, gone!.scene as number] : doc.muted};
}

export function add(clips: Clip[], asset: {id: number; duration?: number | null}): Clip[] {
  return [...clips, {id: freeId(clips), asset_id: asset.id, in: 0, out: round(Math.min(asset.duration || 4, 4)), scene: null, transition: 'cut'}];
}
