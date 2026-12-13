// M4d (docs/production-dashboard-plan.md): frames, the named master pictures shots share, and the project's voice track.
// Pure helpers, tested in frames.test.ts. Everything shown comes from the server; nothing is guessed here.
import type {FileInfo} from './fromVideo.ts';

export type FrameBrief = {id: number; number: number; label: string; name: string; full_label: string; status: 'draft' | 'locked';
  locked: boolean; picture: FileInfo; locked_at: string | null; archived: boolean; used_by: number[]};
export type Frame = FrameBrief & {prompt: {id: number; number: number; shot: number | null; text: string; sha256: string} | null;
  replaced: number; created_at: string | null; approve_problem: string};
export type VoiceTrack = {track: (NonNullable<FileInfo> & {sha256: string; seconds: number | null}) | null;
  history: (NonNullable<FileInfo> & {replaced_at: string | null})[]; label: string};

const pad2 = (n: number) => String(n).padStart(2, '0');
const list = (ns: string[]) => ns.length <= 1 ? (ns[0] || '') : `${ns.slice(0, -1).join(', ')} and ${ns[ns.length - 1]}`;

// "Approved and locked" or "Draft, not yet approved".
export function frameStatus(f: Pick<FrameBrief, 'locked'>): {text: string; tone: 'good' | 'warn'} {
  return f.locked ? {text: 'Approved and locked', tone: 'good'} : {text: 'Draft, not yet approved', tone: 'warn'};
}

// "Used by shots 01, 03 and 04" / "Used by shot 02" / "No shot uses it yet"; with `self`, that shot is left out ("also used by").
export function usedByText(used: number[], self?: number): string {
  const others = used.filter(n => n !== self).map(pad2);
  if (self !== undefined) return others.length ? `Also used by shot${others.length > 1 ? 's' : ''} ${list(others)}` : 'Only this shot uses it';
  return others.length ? `Used by shot${others.length > 1 ? 's' : ''} ${list(others)}` : 'No shot uses it yet';
}

// The frame's Approve button: the owner's click locks it; it needs a picture. Locked: no button, a plain line.
export function approveFrameButton(f: Pick<Frame, 'locked' | 'picture'>): {label: string; enabled: boolean} {
  if (f.locked) return {label: '✓ Approved and locked', enabled: false};
  if (!f.picture) return {label: 'Approve this frame (add its picture first)', enabled: false};
  return {label: 'Approve this frame · Free', enabled: true};
}

// What happens when a draft frame's picture is replaced, said before the owner does it.
export function replaceNote(f: Pick<FrameBrief, 'locked' | 'used_by'>): string {
  if (f.locked) return 'Approved frames never change. To use another picture, make a new frame and link the shots to it.';
  return f.used_by.length > 1 ? `A new picture reaches every shot that uses this frame (${list(f.used_by.map(pad2))}).` : '';
}

// The voice track line: name and length, or the empty state.
export function voiceTrackText(v: VoiceTrack | null | undefined): string {
  if (!v?.track) return 'No voice track yet. Add one to lay it over the full video (optional).';
  const secs = v.track.seconds != null ? ` · ${v.track.seconds.toFixed(1)} s` : '';
  return `${v.track.name}${secs}${v.history.length ? ` · ${v.history.length} earlier track${v.history.length === 1 ? '' : 's'} kept` : ''}`;
}
