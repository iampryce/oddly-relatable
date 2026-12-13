// The chat-first Home (owner's UX standard, docs/UX-STANDARD.md): recent videos with one plain status and one Continue button;
// old and empty items are hidden (never deleted). Pure helpers, tested in home.test.ts.
export type Tone = '' | 'good' | 'warn' | 'bad' | 'busy';
export type HomeItem = {
  key: string; kind: 'explainer' | 'remake' | 'fromvideo'; id: number; title: string; href: string;
  status: {tone: Tone; text: string}; updated: string | null; hidden: boolean;
};

const DAY = 86400000;
export const RECENT = 6;
export const KIND_LABEL: Record<HomeItem['kind'], string> = {explainer: 'Explainer', remake: 'Voiced Skit', fromvideo: 'Voiced Skit · From video'};

// An Explainer's plain status (the list API gives its status word).
export function explainerStatus(status: string): {tone: Tone; text: string} {
  switch (status) {
    case 'idea': return {tone: 'warn', text: 'Waiting for you: paste the story from ChatGPT'};
    case 'story': return {tone: 'warn', text: 'Waiting for you: check the story and the cast'};
    case 'rendering': return {tone: 'busy', text: 'Rendering…'};
    case 'rendered': return {tone: 'warn', text: 'Waiting for you: approve the video'};
    case 'approved': return {tone: 'warn', text: 'Waiting for you: make the final video'};
    case 'exported': return {tone: 'good', text: 'Ready to post'};
    default: return {tone: '', text: status.replace(/_/g, ' ')};
  }
}

// What the owner has to do at each stage, in a few plain words (the API's longer hint is the fallback).
const WAITING: Record<string, string> = {
  audio_upload: 'attach the recording', audio_labelling: 'label the speakers', script_pending: 'write the script',
  outline_review: 'approve the outline', outline_approved: 'build the scenes', script_review: 'approve the script',
  script_approved: 'make the storyboard', storyboard_review: 'approve the storyboard', storyboard_approved: 'start the video',
  video_review: 'approve the video', publish_failed: 'check the upload',
};

const BUSY = ['audio_preparing', 'audio_transcribing', 'outline_generating', 'script_generating', 'storyboard_generating', 'producing', 'publishing'];

// A Remake Audio episode's plain status (stage + the API's one-line next step).
export function episodeStatus(stage: string, nextStep: string): {tone: Tone; text: string} {
  if (stage === 'published') return {tone: 'good', text: 'Posted'};
  if (stage.endsWith('_failed')) return {tone: 'bad', text: `Needs fixing: ${nextStep || stage.replace(/_/g, ' ')}`};
  if (BUSY.includes(stage)) return {tone: 'busy', text: `${(nextStep || 'Working').replace(/\.+$/, '')}…`};
  if (stage === 'final_approved') return {tone: 'good', text: 'Ready to post'};
  return {tone: 'warn', text: `Waiting for you: ${WAITING[stage] || nextStep || stage.replace(/_/g, ' ')}`};
}

// Hidden from Home (never deleted): the old narrated-short flow, and items nobody started more than a day ago.
function isHidden(kind: HomeItem['kind'], status: string, stage: string, created: string | null, now: number, narrated: boolean): boolean {
  if (narrated) return true;
  const old = created ? now - Date.parse(created) > DAY : false;
  if (kind === 'explainer') return status === 'idea' && old;
  return stage === 'audio_upload' && old;
}

export function itemFromShort(s: {id: number; title?: string; idea?: string; status: string; updated_at?: string | null; created_at?: string | null},
    now = Date.now()): HomeItem {
  return {key: `x${s.id}`, kind: 'explainer', id: s.id, title: s.title || s.idea || `Short ${s.id}`, href: `/explainer/${s.id}`,
    status: explainerStatus(s.status), updated: s.updated_at || null, hidden: isHidden('explainer', s.status, '', s.created_at || s.updated_at || null, now, false)};
}

export function itemFromEpisode(e: {id: number; title: string; stage: string; next_step?: string; kind?: string | null; updated_at?: string | null;
    created_at?: string | null}, now = Date.now()): HomeItem {
  return {key: `e${e.id}`, kind: 'remake', id: e.id, title: e.title || `Episode ${e.id}`, href: `/episodes/${e.id}`,
    status: episodeStatus(e.stage, e.next_step || ''), updated: e.updated_at || null,
    hidden: isHidden('remake', '', e.stage, e.created_at || e.updated_at || null, now, e.kind === 'narrated_short')};
}

// A Voiced Skit "From video" shot list: the API already gives one plain status. Hidden (never deleted) when nobody
// started it more than a day ago, like the others.
export function itemFromFromVideo(p: {id: number; title: string; step: string; status: {tone: Tone; text: string};
    counts?: {shots: number}; updated_at?: string | null; created_at?: string | null}, now = Date.now()): HomeItem {
  const created = p.created_at || p.updated_at || null;
  const old = created ? now - Date.parse(created) > DAY : false;
  return {key: `v${p.id}`, kind: 'fromvideo', id: p.id, title: p.title || `Shot list ${p.id}`, href: `/voiced/from-video/${p.id}`,
    status: p.status, updated: p.updated_at || null, hidden: old && !(p.counts?.shots) && p.step === 'setup'};
}

export function recentItems(items: HomeItem[]): HomeItem[] {
  const byNewest = (a: HomeItem, b: HomeItem) => (Date.parse(b.updated || '') || 0) - (Date.parse(a.updated || '') || 0);
  return items.filter(i => !i.hidden).sort(byNewest).slice(0, RECENT);
}
