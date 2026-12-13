// The shared library (M4a of docs/production-dashboard-plan.md): characters and sets with one global id and numbered versions,
// and the shared acting bible. Pure helpers, tested in library.test.ts. Texts are shown and copied exactly as stored.
import type {FileInfo, Voice} from './fromVideo.ts';

export type Angle = {id: number; label: string; picture: FileInfo; archived: boolean};
export type Version = {
  id: number; number: number; status: 'draft' | 'locked'; locked: boolean; locked_at: string | null; created_at: string | null;
  source: string; picture: FileInfo; replaced: number; voice: Voice | null; angles: Angle[]; edits: number;
  description: string; headwear: string; accessories: string; torso_colour: string; sheet_prompt: string; set_notes: string;
};
export type UsedBy = {project_id: number; title: string; ref_id: number; name: string; version: number; project_archived: boolean};
export type Item = {
  id: number; gid: string; kind: 'character' | 'set'; name: string; archived: boolean; versions: number;
  newest_locked: number | null; newest: number | null; drafts: number[]; picture: FileInfo; used_by: UsedBy[]; all?: Version[];
};
export type BibleVersion = {id: number; number: number; text: string; at: string | null; approved_at: string | null; source: string;
  used_by: {id: number; title: string}[]};
// what a project's reference says about its library version
export type RefLibrary = {gid: string; item_id: number; version_id: number; number: number; status: 'draft' | 'locked'; versions: number;
  newer_locked: number[]; newer_drafts: number[]};

export const LIB = '/voiced/library';
export const libraryHref = (kind: 'character' | 'set') => kind === 'set' ? `${LIB}/sets` : LIB;
export const itemHref = (gid: string) => `${LIB}/item/${gid}`;
export const bibleHref = `${LIB}/acting-bible`;

export const TEXT_LABEL: Record<string, string> = {
  description: 'What identifies it', headwear: 'Headwear', accessories: 'Accessories', torso_colour: 'Torso colour',
  sheet_prompt: 'Character sheet prompt', set_notes: 'Set notes (furniture, layout, lighting, continuity)',
};
// the text fields a character or a set has, in the order they are shown
export function textFields(kind: 'character' | 'set'): string[] {
  return kind === 'set' ? ['description', 'sheet_prompt', 'set_notes'] : ['description', 'headwear', 'accessories', 'torso_colour', 'sheet_prompt'];
}
export function fieldLabel(kind: 'character' | 'set', field: string): string {
  return kind === 'set' && field === 'sheet_prompt' ? 'Room prompt' : kind === 'set' && field === 'description' ? 'Description' : TEXT_LABEL[field] || field;
}

// "Version 2 · Locked" / "Version 3 · Draft, not yet locked"
export function versionLabel(v: Pick<Version, 'number' | 'status'>): string {
  return `Version ${v.number} · ${v.status === 'locked' ? 'Locked' : 'Draft, not yet locked'}`;
}

// Where a version came from, in plain words.
export function sourceText(source: string): string {
  if (source === 'step1 paste') return 'from a Step 1 paste';
  if (source === 'moved from project') return 'moved in from a project';
  return source === 'typed' ? 'made here' : source;   // e.g. "copied from version 2"
}

// One line for the library list: "Used by 2 projects (Plant test: v2; Gym card: v1)" or "Not used by a project".
export function usedByText(used: UsedBy[]): string {
  if (!used.length) return 'Not used by a project';
  return `Used by ${used.length} project${used.length === 1 ? '' : 's'} (${used.map(u => `${u.title || 'Untitled'}: v${u.version}`).join('; ')})`;
}

// Why a version cannot be locked yet, or '' when it can (the same rules as the server).
export function lockProblem(kind: 'character' | 'set', name: string, v: Pick<Version, 'picture' | 'description' | 'headwear' | 'accessories' | 'torso_colour'>): string {
  if (!v.picture) return `Add the ${kind === 'set' ? 'picture of the set' : 'full-body picture'} of ${name} first.`;
  if (kind === 'character' && ![v.description, v.headwear, v.accessories, v.torso_colour].some(t => (t || '').trim()))
    return `Write what identifies ${name} (headwear, torso colour, accessories) first.`;
  return '';
}

// What a project card says about its library version, and what it can switch to.
export function refLibraryText(l: RefLibrary): string {
  const parts = [`Uses version ${l.number} (${l.status === 'locked' ? 'locked' : 'draft, not yet locked'})`];
  if (l.newer_locked.length) parts.push(`newer locked: ${l.newer_locked.map(n => `v${n}`).join(', ')}`);
  if (l.newer_drafts.length) parts.push(`newer draft${l.newer_drafts.length === 1 ? '' : 's'}: ${l.newer_drafts.map(n => `v${n}`).join(', ')}`);
  return parts.join(' · ');
}

// The acting bible version a project uses, in plain words.
export function bibleLabel(b: Pick<BibleVersion, 'number' | 'approved_at'> | null | undefined): string {
  if (!b) return 'No acting bible chosen for this project yet';
  return `Acting bible version ${b.number}${b.approved_at ? ` (approved ${new Date(b.approved_at).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'})})` : ' (not approved)'}`;
}
