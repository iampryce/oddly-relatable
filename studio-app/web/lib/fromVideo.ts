// Voiced Skit "From video" (docs/voiced-from-video-plan-v2.md): pure helpers for the shot-list screens, tested in
// fromVideo.test.ts. The prompt texts are never changed here: Copy buttons copy the stored text as it is.
export type Tone = '' | 'good' | 'warn' | 'bad' | 'busy';
export type FileInfo = {name: string; size: number; type: string; added_at: string | null; url: string} | null;
export type Flag = {kind: string; message: string; name?: string};
export type Voice = ({source: 'upload'} & NonNullable<FileInfo>) | {source: 'library'; id: string; label: string; gender: string; description: string};
export type Ref = {id: number; name: string; kind: 'character' | 'set'; position: number; picture: FileInfo; archived: boolean; replaced: number;
  description?: string; locked?: boolean; locked_at?: string | null; voice?: Voice | null;
  role?: string; headwear?: string; accessories?: string; torso_colour?: string; sheet_prompt?: string; set_notes?: string;
  // M4a: the shared-library version this project uses (the picture, texts and voice above are that version's)
  library?: import('./library.ts').RefLibrary};
export type Shot = {
  number: number; start_s: number | null; end_s: number | null; seconds: number | null; speaker: string; line: string;
  image_prompt: string; video_prompt: string; refs: string[]; extra: Record<string, string>;
  status: 'todo' | 'image_ready' | 'clip_ready' | 'approved' | 'redo'; status_label: string; status_text: string;
  image: FileInfo; clip: FileInfo; notes: string; flags: Flag[]; archived: boolean; approved_at: string | null;
  references?: {name: string; ref: Ref | null}[]; history?: any[]; files_history?: any[];
  prev?: number | null; next?: number | null; of?: number;
  frame?: import('./frames.ts').FrameBrief | null;                     // M4d: the start frame (its picture is `image`)
  frames?: {id: number; full_label: string; locked: boolean}[];         // M4d: the frames this shot can link to
  references_zip?: RefZip;     // P2: what Download references gives for this shot (from the server, never guessed here)
  prefix_warnings?: string[];   // M4a: the prompt is missing the locked prefix as a line of its own (a warning only; the prompt is never changed)
} & Partial<Record<ActingField, string>> & import('./trace.ts').Trace;   // M4b: prompt versions, uploads, snapshots
// The acting breakdown ChatGPT writes per shot (all optional, all verbatim).
export type ActingField = 'audio_moment' | 'acting_table' | 'start_expression' | 'primary_action' | 'secondary_action' | 'listener_reaction';
export const ACTING_LABEL: [ActingField, string][] = [
  ['audio_moment', 'Audio moment'], ['start_expression', 'Starting expression'], ['primary_action', 'Primary action'],
  ['secondary_action', 'Secondary action'], ['listener_reaction', 'Listener reaction'], ['acting_table', 'Acting table'],
];
// The acting fields this shot has, in a fixed order, with the stored text as it is.
export function actingFields(s: Partial<Record<ActingField, string>>): [ActingField, string, string][] {
  return ACTING_LABEL.filter(([k]) => (s[k] || '').trim()).map(([k, label]) => [k, label, s[k] as string]);
}
// kind "library_match": a Step 1 name already in the shared library; nothing is linked by guess, the owner chooses.
export type ParseFlag = {kind: string; message: string; raw: string; name?: string; ref_kind?: 'character' | 'set';
  options?: {gid: string; name: string; used_by: number}[]; resolved?: string};
export type Project = {
  id: number; title: string; notes: string; step: 'setup' | 'paste' | 'shots'; archived: boolean; created_at: string | null;
  updated_at: string | null; status: {tone: Tone; text: string};
  counts: {shots: number; approved: number; images: number; clips: number; flagged?: number; frames?: number};
  shots?: Shot[]; archived_shots?: {number: number; line: string}[]; references?: Ref[]; missing_references?: string[];
  pastes?: number; last_paste?: PasteResult | null;
};

export type PasteResult = {id?: number; at?: string | null; added: number[]; updated: number[]; unchanged: number[];
  archived_updated?: number[]; flags: ParseFlag[]; found: number;
  step1?: boolean; refs_added?: string[]; refs_updated?: string[]; refs_unchanged?: string[]; speakers?: boolean;
  refs_drafts?: {name: string; number: number; uses: number}[]};

export const BASE = '/voiced/from-video';
export const projectHref = (id: number) => `${BASE}/${id}`;
export const shotHref = (id: number, n: number) => `${BASE}/${id}/shot/${n}`;
export const refsHref = (id: number) => `${BASE}/${id}/refs`;
export const archivedHref = (id: number) => `${BASE}/${id}/archived`;
export const rulesHref = (id: number) => `${BASE}/${id}/rules`;
export const referenceHref = (id: number) => `${BASE}/${id}/reference`;
export const framesHref = (id: number) => `${BASE}/${id}/frames`;         // M4d: frames (named master pictures)   // M4c: the reference pack (test only, private)
export type MediaKind = 'media' | 'images' | 'clips' | 'uploads';
export const mediaHref = (id: number, kind: MediaKind) => `${BASE}/${id}/${kind}`;

// The project frame (docs/UX-STANDARD-v2.md rule 7, milestone 1 of docs/dashboard-flow-style-plan.md): the project menu.
// Only parts that exist are listed; Characters and Scenes come in later milestones. `tab`: also on the phone's bottom bar
// (the four media views share one tab there and switch with the row of buttons at the top of the page).
export type MenuId = 'shots' | 'frames' | 'reference' | MediaKind | 'refs' | 'rules' | 'archived';
export type MenuItem = {id: MenuId; label: string; short: string; href: string; count: number | null; tab: boolean};
export function projectMenu(p: Pick<Project, 'id' | 'counts' | 'references' | 'archived_shots' | 'shots'>, archivedRefs: number): MenuItem[] {
  const m = mediaCounts(p);
  return [
    {id: 'shots', label: 'Shot list', short: 'Shots', href: projectHref(p.id), count: p.counts.shots, tab: true},
    {id: 'frames', label: 'Frames', short: 'Frames', href: framesHref(p.id), count: p.counts.frames ?? null, tab: false},
    {id: 'reference', label: 'Reference', short: 'Ref', href: referenceHref(p.id), count: null, tab: true},
    {id: 'media', label: 'All media', short: 'Media', href: mediaHref(p.id, 'media'), count: m.media, tab: true},
    {id: 'images', label: 'Images', short: 'Images', href: mediaHref(p.id, 'images'), count: m.images, tab: false},
    {id: 'clips', label: 'Clips', short: 'Clips', href: mediaHref(p.id, 'clips'), count: m.clips, tab: false},
    {id: 'refs', label: 'Characters', short: 'Cast', href: refsHref(p.id), count: p.references?.length || 0, tab: true},
    {id: 'rules', label: 'Style and rules', short: 'Rules', href: rulesHref(p.id), count: null, tab: true},
    {id: 'uploads', label: 'Uploads', short: 'Uploads', href: mediaHref(p.id, 'uploads'), count: m.uploads, tab: false},
    {id: 'archived', label: 'Archived', short: 'Archived', href: archivedHref(p.id), count: (p.archived_shots?.length || 0) + archivedRefs, tab: true},
  ];
}
export function menuActive(path: string): MenuId {
  const m = path.match(/^\/voiced\/from-video\/[^/]+\/(frames|reference|refs|rules|archived|media|images|clips|uploads)(\/|$)/);
  return m ? m[1] as MenuId : 'shots';
}
// the phone's bottom bar highlights "All media" for any of the four media views
export const tabActive = (on: MenuId): MenuId => on === 'images' || on === 'clips' || on === 'uploads' ? 'media' : on;

// The media views (milestone 2): read-only, built from the files already on the shots and references. Nothing is generated.
export type MediaItem = {
  key: string; kind: 'image' | 'clip'; file: NonNullable<FileInfo>; label: string; what: string; href: string; poster?: string;
};
export function mediaItems(p: Pick<Project, 'id' | 'shots' | 'references'>, kind: MediaKind): MediaItem[] {
  const out: MediaItem[] = [];
  for (const s of p.shots || []) {
    const label = `Shot ${pad2(s.number)}`;
    if (s.image && kind !== 'clips') out.push({key: `s${s.number}i`, kind: 'image', file: s.image, label, what: 'picture', href: shotHref(p.id, s.number)});
    if (s.clip && kind !== 'images') out.push({key: `s${s.number}c`, kind: 'clip', file: s.clip, label, what: 'clip', href: shotHref(p.id, s.number), poster: s.image?.url});
  }
  if (kind !== 'clips') for (const r of p.references || []) if (r.picture)
    out.push({key: `r${r.id}`, kind: 'image', file: r.picture, label: r.name, what: r.kind === 'set' ? 'set' : 'character', href: refsHref(p.id)});
  // Uploads: every file you added, newest first (files without a date last, in shot order)
  if (kind === 'uploads') return out.map((m, i) => ({m, i})).sort((a, b) =>
    (b.m.file.added_at || '').localeCompare(a.m.file.added_at || '') || a.i - b.i).map(x => x.m);
  return out;
}
export function mediaCounts(p: Pick<Project, 'id' | 'shots' | 'references'>): Record<MediaKind, number> {
  const all = mediaItems(p, 'media');
  return {media: all.length, images: all.filter(m => m.kind === 'image').length, clips: all.filter(m => m.kind === 'clip').length, uploads: all.length};
}
export const MEDIA_EMPTY: Record<MediaKind, string> = {
  media: 'No pictures or clips yet. Add them on each shot card, and reference pictures on the References page.',
  images: 'No pictures yet. Add them on each shot card, and reference pictures on the References page.',
  clips: 'No clips yet. Add each clip on its shot card.',
  uploads: 'Nothing added yet. Pictures and clips you add on the shot cards and the References page show here, newest first.',
};

// The chat's first message: what to paste, and when. The chat only reads pastes for now (no paid calls, no new backend).
export function chatOpening(p: Pick<Project, 'step' | 'counts'>): string {
  if (p.step === 'setup') return 'First give the shot list a name and your notes. Then paste ChatGPT\'s answer here.';
  if (!p.counts.shots) return 'Paste ChatGPT\'s whole answer here, as it is: the Step 1 answer (cast and rooms) or the shot list.';
  return 'Paste the next batch from ChatGPT here. New shots are added; shots with the same number are updated, and their pictures and clips are kept.';
}

export const pad2 = (n: number) => String(n).padStart(2, '0');

// 65.5 -> "1:05.5"; 3 -> "0:03"
export function clock(s: number): string {
  const m = Math.floor(s / 60);
  const rest = s - m * 60;
  const whole = Math.floor(rest + 1e-9);
  const frac = Math.round((rest - whole) * 10);
  return `${m}:${pad2(whole)}${frac ? `.${frac}` : ''}`;
}

export function timeText(shot: Pick<Shot, 'start_s' | 'end_s' | 'seconds'>): string {
  if (shot.start_s != null && shot.end_s != null) return `${clock(shot.start_s)}–${clock(shot.end_s)} · ${+(shot.seconds ?? shot.end_s - shot.start_s).toFixed(2)} s`;
  if (shot.seconds != null) return `${+shot.seconds.toFixed(2)} s`;
  return 'no time';
}

export function statusTone(status: Shot['status']): Tone {
  return status === 'approved' ? 'good' : status === 'redo' ? 'bad' : 'warn';
}

// One plain line for the list: "4 shots · 1 approved · pictures 3 · clips 2"
export function progressText(c: Project['counts']): string {
  if (!c.shots) return 'No shots yet';
  return `${c.shots} shot${c.shots === 1 ? '' : 's'} · ${c.approved} approved · pictures ${c.images} of ${c.shots} · clips ${c.clips} of ${c.shots}`;
}

// What the last paste did, in plain words.
export function pasteSummary(r: PasteResult): string {
  if (r.step1) {
    const names = (ns?: string[]) => (ns || []).join(', ');
    const bits: string[] = [];
    if (r.refs_added?.length) bits.push(`added ${names(r.refs_added)} to Characters`);
    if (r.refs_updated?.length) bits.push(`updated the texts of ${names(r.refs_updated)} (the old texts are kept)`);
    for (const d of r.refs_drafts || []) bits.push(`${d.name}: new draft version ${d.number}, not yet locked (this project still uses version ${d.uses})`);
    if (r.refs_unchanged?.length) bits.push(`${names(r.refs_unchanged)} unchanged`);
    if (r.speakers) bits.push('kept the who-speaks-and-listens table on Style and rules');
    return `Step 1 answer: ${bits.length ? bits.join('; ') : 'nothing could be placed'}.`;
  }
  const list = (ns: number[]) => ns.map(pad2).join(', ');
  const parts: string[] = [];
  if (r.added.length) parts.push(`Added shot${r.added.length === 1 ? '' : 's'} ${list(r.added)}`);
  if (r.updated.length) parts.push(`updated shot${r.updated.length === 1 ? '' : 's'} ${list(r.updated)} (their pictures and clips are kept; the old text is in each shot's history)`);
  if (r.unchanged.length) parts.push(`shot${r.unchanged.length === 1 ? '' : 's'} ${list(r.unchanged)} unchanged`);
  if (!parts.length) parts.push('No shots were found in this paste');
  const text = parts.join('; ');
  return text.charAt(0).toUpperCase() + text.slice(1) + '.';
}

// The message the owner pastes into ChatGPT when a shot is wrong. ChatGPT rewrites the prompts; the owner never edits them.
export function correctionMessage(shot: Pick<Shot, 'number'>, problem: string): string {
  const what = problem.trim();
  return [
    `Please rewrite shot ${pad2(shot.number)} only.`,
    '',
    `What is wrong: ${what || '(describe the problem here)'}`,
    '',
    `Reply with shot ${pad2(shot.number)} in the same format as before: a "Shot ${pad2(shot.number)}" heading with the time, then the lines`,
    'Who speaks, Spoken line, Image prompt, Video prompt, Characters and Set. Keep everything that was right; change only what fixes the problem.',
  ].join('\n');
}

// The shot card's one main button: what the owner does next.
export function nextAction(shot: Pick<Shot, 'status' | 'image' | 'clip'>): 'image' | 'clip' | 'review' | 'next' {
  if (shot.status === 'approved') return 'next';
  if (shot.status === 'redo') return shot.image ? 'clip' : 'image';
  if (!shot.image) return 'image';
  if (!shot.clip || shot.status === 'image_ready') return 'clip';
  return 'review';
}

// ---- P2: the shot card's quick actions (Copy prompt, Download references, Next shot) ----
export type RefZip = {files: {file: string; name: string; kind: 'character' | 'set' | 'frame'; draft: boolean}[]; missing: string[]; drafts: string[]};

// The prompt the big Copy prompt button copies: the image prompt until the shot has a picture, then the video prompt.
// The text is the stored string itself, unchanged (nothing trimmed, added or prepended). M4d: a shot linked to a frame
// that has a prompt copies the frame's prompt (the picture is the frame's, so that is the prompt it is made from).
export function mainPrompt(s: Pick<Shot, 'image' | 'image_prompt' | 'video_prompt' | 'frame_prompt'>): {which: 'image' | 'video'; text: string; label: string} {
  const which = s.image ? 'video' : 'image';
  const text = which === 'image' ? (s.frame_prompt ? s.frame_prompt.text : s.image_prompt) : s.video_prompt;
  return {which, text, label: text ? `Copy prompt (${which})` : `No ${which} prompt yet`};
}

// Which of the three quick-action buttons is the main one (UX standard: one main button). Before the picture or the clip:
// Copy prompt. When the clip is in and waits for your check, the main button is Approve, further down. When the shot is
// approved: Next shot.
export function mainQuickAction(s: Pick<Shot, 'status' | 'image' | 'clip'>): 'copy' | 'next' | null {
  const n = nextAction(s);
  return n === 'image' || n === 'clip' ? 'copy' : n === 'next' ? 'next' : null;
}

// Next shot: the following shot that is not archived (the server gives `next` that way), or back to the shot list.
export function nextShotLink(pid: number, s: Pick<Shot, 'next'>): {href: string; label: string} {
  return s.next ? {href: shotHref(pid, s.next), label: `Next shot (${pad2(s.next)}) →`} : {href: projectHref(pid), label: 'Back to the shot list'};
}

export function referencesZipHref(pid: number, n: number): string {
  return `/api/from-video/projects/${pid}/shots/${n}/references.zip`;
}

// The note under Download references: what is left out and what is still a draft. Empty when there is nothing to say.
export function referencesZipNote(z: RefZip | undefined): string {
  if (!z) return '';
  const names = (a: string[]) => a.length === 1 ? a[0] : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`;
  const bits = [];
  if (z.missing.length) bits.push(`${names(z.missing)} ${z.missing.length === 1 ? 'has' : 'have'} no picture yet: not in the zip.`);
  if (z.drafts.length) bits.push(`${names(z.drafts)} ${z.drafts.length === 1 ? 'is a draft' : 'are drafts'}, not locked.`);
  return bits.join(' ');
}

export const FIELD_LABEL: Record<string, string> = {
  start_s: 'Start', end_s: 'End', seconds: 'Length', speaker: 'Who speaks', line: 'Spoken line', image_prompt: 'Image prompt',
  video_prompt: 'Video prompt', refs: 'References', extra: 'Other details',
};

export function historyValue(v: unknown): string {
  if (v == null) return '(empty)';
  if (Array.isArray(v)) return v.join(', ') || '(none)';
  if (typeof v === 'object') return Object.entries(v as Record<string, string>).map(([k, x]) => `${k}: ${x}`).join('\n') || '(none)';
  return String(v) || '(empty)';
}

export function megabytes(bytes: number): string {
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

// ---------------------------------------------------------------- characters (milestone 3)
// A character is made once (a full-body picture, what identifies it, an optional voice), then locked. The style lock is one
// editable text setting shared by every project. The studio never changes ChatGPT's prompts: the locks are copied separately.

export function voiceText(v: Voice | null | undefined): string {
  if (!v) return 'No voice yet';
  return v.source === 'upload' ? `Your recording: ${v.name}` : `Voice library: ${v.label}`;
}

// Why a reference cannot be locked yet, or '' when it can.
export function lockProblem(r: Pick<Ref, 'name' | 'kind' | 'picture' | 'description'> & Partial<Pick<Ref, 'headwear' | 'accessories' | 'torso_colour'>>): string {
  if (!r.picture) return `Add the ${r.kind === 'set' ? 'picture of the set' : 'full-body picture'} first.`;
  if (r.kind === 'character' && ![r.description, r.headwear, r.accessories, r.torso_colour].some(t => (t || '').trim()))
    return `Write what identifies ${r.name} (headwear, torso colour, accessories) first.`;
  return '';
}

type LockRef = Pick<Ref, 'name' | 'kind' | 'description' | 'locked'> & Partial<Pick<Ref, 'headwear' | 'accessories' | 'torso_colour'>>;
// One line per locked character or set; the stored texts are joined as they are, never rewritten.
function lockLines(refs: LockRef[]): string[] {
  return refs.filter(r => r.locked).map(r => {
    const parts = [r.description, r.headwear && `headwear: ${r.headwear}`, r.accessories && `accessories: ${r.accessories}`,
      r.torso_colour && `torso colour: ${r.torso_colour}`].filter(t => (t || '').trim()).map(t => (t as string).trim());
    return `- ${r.name} (${r.kind === 'set' ? 'set' : 'character'})${parts.length ? `: ${parts.join('; ')}` : ''}`;
  });
}

// "Copy opening message for ChatGPT": the saved opening template, then the style lock, each exactly as stored, a blank
// line between them. An empty part is left out.
export function openingMessage(template: string, styleLock: string): string {
  return [template, styleLock].filter(t => t.trim()).join('\n\n');
}

// The project's own style lock (Style and rules) when it has one; otherwise the studio-wide one (Characters page).
export type TextInfo = {text: string; at: string | null; source: string; versions: number; studio_wide: boolean};
export type Texts = Record<'style_lock' | 'rules' | 'speakers' | 'opening_template' | 'image_prefix' | 'video_prefix', TextInfo> & {
  // M4a: the acting bible is shared (Library); a project pins one approved version. `versions` counts this project's own
  // older acting-bible texts (before M4a), kept read-only.
  acting_bible: TextInfo & {pinned: import('./library.ts').BibleVersion | null; approved: {id: number; number: number}[]};
};
export function styleLockFor(texts: Partial<Texts> | null | undefined, studio: string): string {
  const own = texts?.style_lock?.text || '';
  return own.trim() ? own : studio;
}

// The text to give ChatGPT once per shot list: the style lock, then every locked character and set.
export function characterSheet(styleLock: string, refs: LockRef[]): string {
  const lines = lockLines(refs);
  const parts = [];
  if (styleLock.trim()) parts.push(`Style lock (keep it in every image and video prompt):\n${styleLock.trim()}`);
  if (lines.length) parts.push(`Locked characters and sets (I attach their pictures; keep them exactly as they are):\n${lines.join('\n')}`);
  return parts.join('\n\n');
}

// The same, for the characters and sets ONE shot names, in the shot's order.
export function shotLockText(styleLock: string, named: {name: string; ref: LockRef | null}[]): string {
  return characterSheet(styleLock, named.map(n => n.ref).filter((r): r is NonNullable<typeof r> => !!r));
}
