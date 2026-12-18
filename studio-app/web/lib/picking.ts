// Choosing several clips before downloading them, and staying on the results while doing it.

/** Clips can be ticked when they may be downloaded as they are. */
export const selectable = (c: {status: string; downloads: boolean; rights: {status: string}; permission?: {confirmed_by?: string}; acquisition?: {blocked?: boolean}}) =>
  c.status === 'found' && c.downloads && !c.acquisition?.blocked && (c.rights.status === 'allowed' || !!c.permission?.confirmed_by);

/** Clips the owner can actually have: ready to tick, or already chosen. The rest are only for looking. */
export const obtainable = (c: Parameters<typeof selectable>[0]) => c.status === 'approved' || selectable(c);

/** Scenes were searched and nothing is written yet, with fewer clips than scenes: the owner is still picking. */
export const stillPicking = (s: {script: {scenes?: unknown[]}; scene_plan: unknown[]}, clips: number) =>
  !s.script.scenes?.length && s.scene_plan.length > 0 && clips < s.scene_plan.length;
