// The cast step of the pose-sheet renderer: what the dashboard says about a character's pose sheet, in plain words (owner's UX standard:
// one plain status, the price on the button, a confirm before money is spent, retries counted inside the cap).
export type SheetJob = {id: number; status: string; progress: {done?: number; total?: number; pose?: string; spent?: number}; error: string; only?: string[] | null};
export type Anchor = {head?: {cx: number; cy: number; d: number}; feet_x?: number[]; floor_y?: number; hip?: number[]; hands?: number[][]; bbox?: number[]; size?: number[]};
export type SheetView = {
  character: number; name: string; pose_count: number; poses: string[]; have: string[]; ready: boolean; price_usd: number;
  per_pose: {pose: string; refs: number; usd: number}[]; redo_usd: Record<string, number>; attempts: Record<string, number>;
  spent_usd: number; cap_usd: number; over_cap: boolean; model: string; approved: boolean; job: SheetJob | null;
  images: Record<string, string>; anchors: Record<string, Anchor>; identity: string | null;
};

const usd = (n: number) => `$${n.toFixed(2)}`;
export const running = (v: SheetView) => !!v.job && (v.job.status === 'queued' || v.job.status === 'running');
export const poseLabel = (p: string) => p.replace(/_/g, ' ');

// One plain status line.
export function sheetStatus(v: SheetView): string {
  if (running(v)) {
    const p = v.job!.progress || {};
    return p.total ? `Drawing poses: ${p.done || 0} of ${p.total} done…` : 'Drawing poses… starting';
  }
  if (v.job && v.job.status === 'failed') return 'Something went wrong while drawing the poses';
  if (v.ready && v.approved) return `Approved: used for every video with ${v.name}`;
  if (v.ready) return 'Ready for your review: check the poses, then approve';
  if (!v.have.length) return `No pose sheet yet for ${v.name}`;
  return `${v.have.length} of ${v.pose_count} poses drawn`;
}

// The one main button: what it says (character name, pose count, price) and whether it can be pressed.
export function sheetButton(v: SheetView): {label: string; disabled: boolean; why: string} {
  if (v.ready) return {label: v.approved ? 'Approved' : 'Approve the sheet', disabled: v.approved, why: ''};
  if (running(v)) return {label: 'Drawing poses…', disabled: true, why: 'Already running; this page updates by itself.'};
  const all = v.per_pose.length === v.pose_count;
  const label = all ? `Make ${v.name}'s ${v.pose_count} poses · ${usd(v.price_usd)}` : `Make the ${v.per_pose.length} missing poses · ${usd(v.price_usd)}`;
  if (v.over_cap) return {label, disabled: true, why: `This would pass the ${usd(v.cap_usd)} limit for one character (${usd(v.spent_usd)} already spent).`};
  return {label, disabled: false, why: ''};
}

export function sheetConfirmText(v: SheetView): string {
  return `This will spend ${usd(v.price_usd)} for ${v.per_pose.length} poses of ${v.name}. So far this character has used ${usd(v.spent_usd)} of its ${usd(v.cap_usd)} limit; retries count inside it.`;
}

export function redoLabel(v: SheetView, pose: string): string {
  return `Redo · ${usd(v.redo_usd[pose] ?? 0)}`;
}

export function redoConfirmText(v: SheetView, pose: string): string {
  const n = v.attempts[pose] || 1;
  return `Draw the ${poseLabel(pose)} pose again for ${usd(v.redo_usd[pose] ?? 0)} (try ${n + 1} for this pose). The sheet will need approving again. Used so far ${usd(v.spent_usd)} of ${usd(v.cap_usd)}.`;
}

export function sheetErrorText(message: string): string {
  if (/cap/i.test(message) && /character/i.test(message)) return `${message} Nothing was spent.`;
  if (/not configured|credentials|api key/i.test(message)) return `${message} Add the WaveSpeed key in Settings, then try again.`;
  return `${message} Nothing is charged for a failed image; press the button again to continue from where it stopped.`;
}

export type Shape = {kind: 'circle' | 'line' | 'dot' | 'rect'; x: number; y: number; r?: number; w?: number; h?: number; label?: string};

// What the overlay draws for one pose, in the image's own pixels (so an SVG with that viewBox lines up with the picture).
export function overlayShapes(a: Anchor | undefined): Shape[] {
  if (!a) return [];
  const out: Shape[] = [];
  if (a.head) out.push({kind: 'circle', x: a.head.cx, y: a.head.cy, r: a.head.d / 2, label: 'head'});
  if (a.floor_y != null && a.feet_x) out.push({kind: 'line', x: a.feet_x[0], y: a.floor_y, w: a.feet_x[a.feet_x.length - 1] - a.feet_x[0], label: 'floor'});
  if (a.hip) out.push({kind: 'dot', x: a.hip[0], y: a.hip[1], r: 14, label: 'hip'});
  (a.hands || []).forEach((h, i) => out.push({kind: 'dot', x: h[0], y: h[1], r: 12, label: `hand ${i + 1}`}));
  if (a.bbox) out.push({kind: 'rect', x: a.bbox[0], y: a.bbox[1], w: a.bbox[2] - a.bbox[0], h: a.bbox[3] - a.bbox[1]});
  return out;
}
