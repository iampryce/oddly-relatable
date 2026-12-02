// Explainer Shorts (code engine): pure helpers for the flow page and the library (tested in explainer.test.ts).
// The flow: idea -> ChatGPT prompt -> pasted story JSON -> review (flags) -> cast and sets -> preview stills -> render
// -> music -> approve -> export. Every step is a dashboard action; nothing needs the command line.

export type Flag = {where: string; kind: string; message: string; value?: unknown};
export type Step = {who?: string; action?: string; emotion?: string; target?: string; detail?: string; seconds?: number; [k: string]: unknown};
export type Beat = {beat: number; seconds: number; steps: Record<string, Step[]>};
export type JobView = {id: number; status: string; progress: {frames_done?: number; frames?: number}; error: string} | null;
export type Track = {id: number; title: string; artist: string; source: string; source_label: string; risk: string;
  licence_url: string; platforms: string[]; moods: string[]; content_id: boolean; claimed: boolean; duration: number;
  file_name: string; waveform: number[]; integrated_lufs: number | null; notes: string; last_used?: string | null;
  mood_match?: boolean; warnings?: string[]};
export type Short = {id: number; title: string; idea: string; prompt: string; story: any; status: string; flags: Flag[];
  plan: any[]; seconds: number | null; beat_starts: number[] | null; style: string | null; music_mood: string | null;
  characters: Record<string, any>; panels: {id: string; label: string | null; set: string; cast: string[]}[];
  beats: Beat[]; end_card: any; thumbnail_hook: string;
  render: {job: JobView; url: string | null; stale: boolean};
  music: {track: Track | null; offset: number};
  final: {job: JobView; url: string | null; thumbnail: string | null; caption: string};
  approved_at: string | null; channel?: import('./channels').Channel | null; platform_warnings: string[]; openai_key: boolean};

export const STATUS_LABEL: Record<string, string> = {
  idea: 'Idea: waiting for the story', story: 'Story pasted', rendering: 'Rendering', rendered: 'Rendered',
  approved: 'Approved', exported: 'Exported',
};

export const FLAG_LABEL: Record<string, string> = {
  new_action_needed: 'New action needed', unknown_emotion: 'Unknown emotion', unknown_set: 'Unknown set',
  unsupported_style: 'Style not available', character: 'Character', unknown_prop: 'Unknown prop', schema: 'Story shape',
  timing: 'Timing', action_error: 'Step not possible', unknown_item: 'Scene item', layout: 'Layout',
  overlap: 'Actors overlap', furniture_not_allowed: 'Furniture not in this set', floor: 'Feet not on the floor', crop: 'Cropped actor', style_lock: 'Off the style lock',
};

// The flow's steps and whether each is done, for the step list at the top of the page.
export function flowSteps(s: Short): {key: string; label: string; done: boolean}[] {
  const hasStory = !!s.story;
  const clean = hasStory && s.flags.length === 0;
  const rendered = !!s.render.url && !s.render.stale;
  return [
    {key: 'idea', label: 'Idea', done: !!s.idea},
    {key: 'story', label: 'Story', done: hasStory},
    {key: 'review', label: 'Review', done: clean},
    {key: 'cast', label: 'Cast and sets', done: clean},
    {key: 'stills', label: 'Preview', done: clean},
    {key: 'render', label: 'Render', done: rendered},
    {key: 'music', label: 'Music', done: rendered && (!!s.music.track || s.status === 'approved' || s.status === 'exported')},
    {key: 'approve', label: 'Approve', done: !!s.approved_at},
    {key: 'export', label: 'Export', done: !!s.final.url},
  ];
}

// Flags grouped by the story part they belong to (beats[2].top[0] -> "Beat 3").
export function flagsByPlace(flags: Flag[]): [string, Flag[]][] {
  const out = new Map<string, Flag[]>();
  for (const f of flags) {
    const m = /^beats\[(\d+)\]/.exec(f.where);
    const key = m ? `Beat ${Number(m[1]) + 1}` : f.where.startsWith('characters.') ? `Character ${f.where.split('.')[1]}`
      : f.where.split(/[.[]/)[0] || 'Story';
    out.set(key, [...(out.get(key) || []), f]);
  }
  return [...out.entries()];
}

export function flagFor(flags: Flag[], beatIndex: number, panel: string, stepIndex: number): Flag | undefined {
  return flags.find(f => f.where === `beats[${beatIndex}].${panel}[${stepIndex}]`);
}

// Edits to the story from the review table (pure: returns a new story).
export function editStep(story: any, beatIndex: number, panel: string, stepIndex: number, patch: Partial<Step>): any {
  const s = structuredClone(story);
  const steps = s.beats?.[beatIndex]?.steps?.[panel];
  if (!steps || !steps[stepIndex]) return story;
  steps[stepIndex] = {...steps[stepIndex], ...patch};
  return s;
}

export function editBeatSeconds(story: any, beatIndex: number, seconds: number): any {
  const s = structuredClone(story);
  if (s.beats?.[beatIndex]) s.beats[beatIndex].seconds = seconds;
  return s;
}

export function editCharacter(story: any, id: string, spec: any): any {
  const s = structuredClone(story);
  s.characters = {...(s.characters || {}), [id]: spec};
  return s;
}

export function editPanelSet(story: any, panelId: string, set: string): any {
  const s = structuredClone(story);
  const p = (s.panels || []).find((x: any) => x.id === panelId);
  if (p) p.set = set;
  return s;
}

// The render job's progress as a percentage (null when unknown).
export function progressPct(job: JobView): number | null {
  if (!job) return null;
  if (job.status === 'succeeded') return 100;
  const {frames_done, frames} = job.progress || {};
  return frames ? Math.min(99, Math.round((100 * (frames_done || 0)) / frames)) : null;
}

// An SVG path for a waveform (peaks 0..1) in a w x h box, mirrored around the middle.
export function waveformPath(peaks: number[], w: number, h: number): string {
  if (!peaks.length) return '';
  const mid = h / 2, step = w / peaks.length;
  return peaks.map((p, i) => `M${(i * step + step / 2).toFixed(1)} ${(mid - p * mid).toFixed(1)}V${(mid + p * mid).toFixed(1)}`).join('');
}

export const fmtSeconds = (s: number | null | undefined) =>
  s == null ? '' : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;

export const RISK_TONE: Record<string, string> = {low: 'good', medium: 'warn', high: 'bad'};

// Licence form check before upload (the server checks again).
export function trackFormErrors(f: {title: string; source: string; licence_url: string; platforms: string[]}): string[] {
  const e: string[] = [];
  if (!f.title.trim()) e.push('Title is required.');
  if (!/^https?:\/\/\S+$/.test(f.licence_url.trim())) e.push('The licence page link is required.');
  if (!f.platforms.length) e.push('Tick the platforms the licence allows.');
  if (f.source === 'youtube_audio_library' && !f.platforms.includes('youtube')) e.push('A YouTube Audio Library track is always allowed on YouTube.');
  return e;
}

// Default platforms for a source (Pixabay and owned: all; YouTube Audio Library: YouTube until "allowed off YouTube").
export function defaultPlatforms(source: string, offYouTube = false): string[] {
  if (source === 'youtube_audio_library') return offYouTube ? ['youtube', 'tiktok', 'facebook'] : ['youtube'];
  return ['youtube', 'tiktok', 'facebook'];
}
