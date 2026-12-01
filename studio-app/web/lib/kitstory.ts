// The pose-sheet renderer inside an Explainer Short: ONE copy (the prompt built from the character's approved poses) and ONE paste (ChatGPT's answer,
// checked on the spot). What the screen says at each step, in plain words (owner's UX standard: one status, one main button).
export type KitCharacter = {id: number; name: string; poses: string[]; identity: string | null};
export type KitFlag = {where: string; message: string};
export type KitCheck = {ok: boolean; story: any; notes: string[]; flags: KitFlag[]; set?: string; set_why?: string; seconds?: number; fix_prompt: string | null};
export type KitRender = {job: number; status: string; progress: {frames_done?: number; frames?: number}; error: string; url: string | null; seconds?: number; set?: string};

export function characterLine(c: KitCharacter): string {
  return `${c.name} · ${c.poses.length} poses`;
}

// The one status line under the paste box.
export function checkStatus(c: KitCheck | null): string {
  if (!c) return 'Paste ChatGPT\'s whole answer, then check it.';
  if (c.ok && c.notes.length) return `Ready. ${c.notes.length} small ${c.notes.length === 1 ? 'change was' : 'changes were'} made for you (listed below).`;
  if (c.ok) return `Ready: ${c.seconds ? `${c.seconds.toFixed(1)} s` : 'the story'} in the ${c.set} set.`;
  return `${c.flags.length} thing${c.flags.length === 1 ? '' : 's'} to fix. Copy the fix-it prompt, paste it into ChatGPT, then paste the new answer here.`;
}

export function renderStatus(r: KitRender | null): string {
  if (!r) return '';
  if (r.status === 'failed') return `Something went wrong: ${r.error || 'the render failed'}`;
  if (r.status === 'succeeded') return `Done: ${r.seconds ? `${r.seconds.toFixed(1)} s` : 'the preview'} is ready below.`;
  const p = r.progress || {};
  return p.frames ? `Drawing the video: ${Math.round(100 * (p.frames_done || 0) / p.frames)}%` : 'Starting…';
}

export const renderBusy = (r: KitRender | null) => !!r && (r.status === 'queued' || r.status === 'running');

// The render button: free, and only when the answer passed the check.
export function renderButton(c: KitCheck | null, r: KitRender | null): {label: string; disabled: boolean} {
  if (renderBusy(r)) return {label: 'Drawing…', disabled: true};
  return {label: 'Render the preview · $0', disabled: !c || !c.ok};
}
