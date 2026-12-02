// The pose-sheet renderer inside an Explainer Short: ONE copy (the prompt built from the character's approved poses) and ONE paste (ChatGPT's answer,
// checked on the spot). What the screen says at each step, in plain words (owner's UX standard: one status, one main button).
export type KitCharacter = {id: number; name: string; poses: string[]; pose_count?: number; identity: string | null};
export type KitFlag = {where: string; message: string};
export type MissingPose = {beat: number; who: string; word: string; closest: string};
export type NewCharacter = {name: string; look: string};
export type CastRow = {name: string; state: 'approved' | 'needs_approval' | 'new'; saved_id: number | null; look: string; thumb?: string | null; price_usd: number};
export type KitCheck = {ok: boolean; story: any; cast?: CastRow[]; notes: string[]; flags: KitFlag[]; set?: string; set_why?: string; seconds?: number; fix_prompt: string | null;
  missing_poses?: MissingPose[]; new_characters?: NewCharacter[]};
export type KitRender = {job: number; status: string; progress: {frames_done?: number; frames?: number}; error: string; url: string | null; poster?: string | null; file_name?: string; seconds?: number; set?: string};
export type MusicTrack = {id: number; title: string; artist?: string; claimed?: boolean; moods?: string[]};

// The sheet has `pose_count` poses (18); the writer sees fewer ACTIONS (16) because the 3 walk frames are one 'walk'.
export function characterLine(c: KitCharacter): string {
  const n = c.pose_count ?? c.poses.length;
  return n === c.poses.length ? `${c.name} · ${n} poses` : `${c.name} · ${n} poses, ${c.poses.length} actions`;
}
export const ACTIONS_NOTE = 'The 3 walk frames count as one action, "walk".';

// The server's name for an extra pose drawn on request (must match posekit/sheet.custom_slug).
export const customSlug = (name: string) => 'x_' + name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 30);

// What the owner chooses for an action no pose covers: the closest pose (free) or a new pose (a priced step with their go).
export function missingChoiceLabel(m: MissingPose, kind: 'closest' | 'new'): string {
  return kind === 'closest' ? `Use the "${m.closest}" pose (free)` : 'Make a new pose · $0.04 (you confirm first)';
}

// Every character in the story has an approved pose sheet.
export const castReady = (c: KitCheck | null) => !!c && (c.cast || []).every(r => r.state === 'approved');
export const makePosesLabel = (r: CastRow) => `Make ${r.name}'s 18 poses · $${r.price_usd.toFixed(2)}`;

// The track the studio picks for a story: the first usable one tagged with the story's music_mood (skipping the ones already tried), else the first usable one.
export function pickTrack(tracks: MusicTrack[], mood: string | null | undefined, skip: number[] = []): MusicTrack | null {
  const usable = tracks.filter(t => !t.claimed);
  const m = (mood || '').toLowerCase().trim();
  const match = usable.filter(t => m && (t.moods || []).some(x => x.toLowerCase() === m));
  const ordered = [...match, ...usable.filter(t => !match.includes(t))];
  return ordered.find(t => !skip.includes(t.id)) ?? ordered[0] ?? null;
}

export const APPROVED_NOTE = 'Approved and saved to All shorts. Nothing is posted automatically: posting to YouTube, TikTok and Facebook is not connected yet, so download the video and post it by hand.';

// The one status line under the paste box.
export function checkStatus(c: KitCheck | null): string {
  if (!c) return 'Paste ChatGPT\'s whole answer, then check it.';
  if ((c.new_characters || []).length) return `${c.new_characters!.length === 1 ? 'A new character needs' : 'New characters need'} a pose sheet first (below).`;
  if ((c.missing_poses || []).length) return `${c.missing_poses!.length} action${c.missing_poses!.length === 1 ? '' : 's'} need a pose: choose below.`;
  if (c.ok && (c.cast || []).some(r => r.state !== 'approved')) return 'The story is fine. Approve the characters below before rendering.';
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
  return {label: 'Render the preview · $0', disabled: !c || !c.ok || !castReady(c)};
}
