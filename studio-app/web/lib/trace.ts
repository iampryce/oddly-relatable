// M4b (docs/production-dashboard-plan.md): prompt versions, the Copy log, "Made from" and the production snapshot. Pure
// helpers, tested in trace.test.ts. Everything shown comes from the server; nothing is guessed here.
import type {FileInfo} from './fromVideo.ts';
import {itemHref} from './library.ts';

export type PromptVersionRow = {id: number; number: number; sha256: string; paste_id: number | null; at: string | null; copies: number};
export type PromptNow = {id: number; number: number; last_copied: number | null} | null;
export type VersionRef = {version_id: number; gid: string; name: string; kind: 'character' | 'set'; number: number; locked: boolean};
export type MadeFrom = {
  prompt: {kind: 'image' | 'video'; id: number; number: number; sha256: string} | null;
  newest_prompt: number | null; older_prompt: boolean;
  picture: {id: number; attempt: number; recorded: boolean} | null;
  characters: VersionRef[]; sets: VersionRef[];
  style_lock: {number?: number | null; studio?: boolean}; prefix: {kind: string; number: number | null} | null;
};
export type Upload = {id: number; kind: 'picture' | 'clip'; attempt: number; file: FileInfo; added_at: string | null;
  recorded: boolean; note: string; current: boolean; made_from?: MadeFrom | null;
  frame?: {id: number; label: string; full_label: string; locked: boolean} | null};   // M4d: the frame it went into / started from
export type Frozen = {what: string; label: string; name: string; version: number | null; field: string; text: string; sha256: string};
export type Snapshot = {
  id: number; number: number; created_at: string | null; created_by: string;
  style_lock: {number?: number | null; studio?: boolean} | null; acting_bible: {number: number | null} | null; rules: {number: number | null} | null;
  characters: VersionRef[]; sets: VersionRef[]; image_prompt: {number: number} | null; video_prompt: {number: number} | null;
  picture: {attempt: number; file: FileInfo} | null; clip: {attempt: number; file: FileInfo} | null; frozen: Frozen[];
  frame?: {id: number; full_label: string} | null;
};
// M4d: the start frame's prompt (the shot prompt version the frame was made with), when the shot links to a frame that has one.
export type FramePrompt = {id: number; number: number; shot: number | null; text: string; sha256: string; frame: string; last_copied: boolean};
export type Trace = {
  prompt_versions?: {image: PromptVersionRow[]; video: PromptVersionRow[]};
  prompt_now?: {image: PromptNow; video: PromptNow};
  uploads?: Upload[]; snapshots?: Snapshot[]; approve_problem?: string; made_from_limit?: string;
  frame_prompt?: FramePrompt | null;
};

// The body of a Copy press: the version of the prompt shown on the card. null: nothing to record (no prompt yet).
export function copyLogBody(t: Trace, kind: 'image' | 'video'): {version_id: number} | null {
  if (kind === 'image' && t.frame_prompt) return {version_id: t.frame_prompt.id};    // M4d: the start frame's prompt
  const now = t.prompt_now?.[kind];
  return now ? {version_id: now.id} : null;
}

// "version 2" beside a prompt's heading; a note when the newest version was never copied but an older one was.
export function promptVersionText(t: Trace, kind: 'image' | 'video'): string {
  const fp = kind === 'image' ? t.frame_prompt : null;
  if (fp) return `from ${fp.frame}: shot ${String(fp.shot ?? 0).padStart(2, '0')}'s version ${fp.number}` + (fp.last_copied ? ' · you copied it here' : '');
  const now = t.prompt_now?.[kind];
  if (!now) return '';
  const last = now.last_copied;
  return `version ${now.number}` + (last != null && last !== now.number ? ` · you last copied version ${last}` : '');
}

// The Approve button: enabled only with both a picture and a clip, and its words say which is missing.
export function approveButton(s: {image: FileInfo; clip: FileInfo; status: string; approve_problem?: string}): {label: string; enabled: boolean} {
  if (s.status === 'approved') return {label: '✓ Approved', enabled: false};
  if (s.image && s.clip && s.approve_problem) return {label: s.approve_problem, enabled: false};   // M4d: "Approve (approve FRAME_01 first)"
  if (!s.image && !s.clip) return {label: 'Approve (add the picture and the clip first)', enabled: false};
  if (!s.image) return {label: 'Approve (add the picture first)', enabled: false};
  if (!s.clip) return {label: 'Approve (add the clip first)', enabled: false};
  return {label: 'Approve · Free', enabled: true};
}

export function olderPromptNote(u: Upload): string {
  const m = u.made_from;
  return m?.prompt && m.older_prompt ? `made from an older prompt (version ${m.prompt.number})` : '';
}

export type Part = {text: string; href?: string};
// "Made from" as short parts with links: the prompt version, the picture, each character and set version, style lock, prefix.
export function madeFromParts(u: Upload): Part[] {
  const m = u.made_from;
  if (!u.recorded || !m) return [{text: u.note || 'made from: not recorded'}];
  const parts: Part[] = [];
  const kind = u.kind === 'picture' ? 'image' : 'video';
  parts.push(m.prompt ? {text: `${kind} prompt v${m.prompt.number}`, href: `#prompt-${kind}-v${m.prompt.number}`}
    : {text: `no ${kind} prompt copied`});
  if (m.picture) parts.push({text: `picture attempt ${m.picture.attempt}`, href: `#upload-picture-${m.picture.attempt}`});
  if (u.frame) parts.push({text: `${u.frame.full_label} (${u.frame.locked ? 'approved' : 'draft'})`, href: '#start-frame'});
  for (const v of [...m.characters, ...m.sets]) parts.push({text: `${v.name} v${v.number}${v.locked ? '' : ' (draft)'}`, href: itemHref(v.gid)});
  parts.push({text: m.style_lock.studio ? 'studio style lock' : `style lock v${m.style_lock.number}`});
  if (m.prefix) parts.push({text: `${kind} prefix v${m.prefix.number}`});
  return parts;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
// "13 Dec, 14:02" in the given time zone (the browser's own when none is given).
export function shortWhen(iso: string | null, timeZone?: string): string {
  if (!iso) return '';
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23', timeZone}).formatToParts(new Date(iso)).map(p => [p.type, p.value]));
  return `${Number(parts.day)} ${MONTHS[Number(parts.month) - 1]}, ${parts.hour}:${parts.minute}`;
}

// "Approved 13 Dec, 14:02: style lock v2, bible v3, rules v1, Kay v2, Flat v1, image prompt v4, video prompt v2, picture 2, clip 3"
export function snapshotSummary(s: Snapshot, timeZone?: string): string {
  const bits: string[] = [];
  if (s.style_lock) bits.push(s.style_lock.studio ? 'studio style lock' : `style lock v${s.style_lock.number}`);
  if (s.acting_bible) bits.push(`bible v${s.acting_bible.number}`);
  if (s.rules) bits.push(`rules v${s.rules.number}`);
  if (s.frame) bits.push(s.frame.full_label);
  for (const v of [...s.characters, ...s.sets]) bits.push(`${v.name} v${v.number}`);
  if (s.image_prompt) bits.push(`image prompt v${s.image_prompt.number}`);
  if (s.video_prompt) bits.push(`video prompt v${s.video_prompt.number}`);
  if (s.picture) bits.push(`picture ${s.picture.attempt}`);
  if (s.clip) bits.push(`clip ${s.clip.attempt}`);
  return `Approved ${shortWhen(s.created_at, timeZone)}: ${bits.join(', ')}`;
}
