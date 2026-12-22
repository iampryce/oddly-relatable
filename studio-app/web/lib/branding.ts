// Branding kits: helpers for editing a kit's settings. The server validates everything again (api/oddstudio/branding.py);
// these only move values around without changing the objects they are given.

export type Shape = '9:16' | '16:9' | '1:1';
export const SHAPES: Shape[] = ['9:16', '16:9', '1:1'];
export const SHAPE_NAMES: Record<Shape, string> = {'9:16': 'Vertical 9:16', '16:9': 'Landscape 16:9', '1:1': 'Square 1:1'};
/** Parts of a kit that a video shape may change for itself. Pictures, colours and the brand font are shared by all shapes. */
export const SHAPED = ['text', 'watermark', 'intro', 'outro', 'cta', 'end_screen'];

type Obj = Record<string, any>;
const isObj = (v: unknown): v is Obj => !!v && typeof v === 'object' && !Array.isArray(v);

export function getIn(o: Obj, path: string[]): any {
  return path.reduce((x, k) => (x == null ? undefined : x[k]), o);
}

/** A copy of `o` with the value at `path` replaced. */
export function setIn(o: Obj, path: string[], value: unknown): Obj {
  if (!path.length) return value as Obj;
  const [k, ...rest] = path;
  return {...o, [k]: setIn(isObj(o?.[k]) ? o[k] : {}, rest, value)};
}

export function merge(base: Obj, over: Obj): Obj {
  const out: Obj = {...base};
  for (const [k, v] of Object.entries(over)) out[k] = isObj(v) && isObj(out[k]) ? merge(out[k], v) : v;
  return out;
}

/** What a video of this shape uses: the shared settings with that shape's own changes laid over them. */
export function forShape(config: Obj, shape: Shape): Obj {
  const {formats, ...base} = config;
  return merge(base, formats?.[shape] ?? {});
}

/** The path to write to: shared settings, or one shape's own copy of a shared part. */
export function target(shape: Shape | 'all', path: string[]): string[] {
  return shape === 'all' || !SHAPED.includes(path[0]) ? path : ['formats', shape, ...path];
}

/** Only what `after` changes from `before`, as a partial settings object (a story's overrides). */
export function diff(before: Obj, after: Obj): Obj {
  const out: Obj = {};
  for (const [k, v] of Object.entries(after)) {
    if (k === 'schema') continue;
    if (isObj(v)) {
      const d = diff(isObj(before?.[k]) ? before[k] : {}, v);
      if (Object.keys(d).length) out[k] = d;
    } else if (JSON.stringify(v) !== JSON.stringify(before?.[k])) out[k] = v;
  }
  return out;
}

export const percent = (v: number) => `${Math.round(v * 100)}%`;
export const clamp = (v: number, lo = 0, hi = 1) => Math.min(Math.max(v, lo), hi);
