// Publishing packs: what each platform needs, said plainly. Nothing here posts anywhere.
export type PackFields = {title: string; title_options: string[]; caption: string; cta: string; hashtags: string[]; tags: string[];
  pinned_comment: string; thumbnail_text: string; ai_disclosure: 'yes' | 'no' | null; made_for_kids: boolean | null};

export type PackPlatform = {id: string; label: string; cut: 'tall' | 'wide'; title: number; caption: number; caption_label: string; hashtags: number;
  tags: number; pinned_comment: number; cover_text: boolean; kids: boolean; checklist: string[]; unverified: string[]; fields: PackFields;
  full_caption: string; problems: string[]; missing: string[]; has_video: boolean; approved: boolean; cover_url: string; cover_at: number | null};

export const CUT_LABEL = {tall: 'tall (9:16)', wide: 'wide (16:9)'} as const;

export function platformStatus(p: PackPlatform): {text: string; tone: 'good' | 'warn' | 'bad' | 'muted'} {
  if (p.approved) return {text: 'Approved: download it', tone: 'good'};
  if (!p.has_video) return {text: `Needs the ${CUT_LABEL[p.cut]} video`, tone: 'muted'};
  if (p.problems.length) return {text: 'Something to fix', tone: 'bad'};
  if (p.missing.length) return {text: 'Waiting for you: fill it in', tone: 'warn'};
  return {text: 'Waiting for you: approve', tone: 'warn'};
}

// "#a #b, c" -> ['#a', '#b', '#c']; tags are separated by commas and may hold spaces
export const hashtagsFrom = (text: string) => text.split(/[\s,]+/).filter(Boolean).map(h => (h.startsWith('#') ? h : `#${h}`));
export const tagsFrom = (text: string) => text.split(',').map(t => t.trim()).filter(Boolean);

// what goes in the platform's caption box, the same way the server builds it
export const fullCaption = (f: Pick<PackFields, 'caption' | 'cta' | 'hashtags'>) => [f.caption.trim(), f.cta.trim(), f.hashtags.join(' ')].filter(Boolean).join('\n\n');

// text of one platform copied as a starting point for another: only what the other one has
export function copyInto(from: PackFields, to: PackPlatform): PackFields {
  return {...to.fields, caption: from.caption, cta: from.cta, hashtags: from.hashtags.slice(0, to.hashtags),
    title: to.title ? from.title : '', title_options: to.title ? from.title_options : [], tags: to.tags ? from.tags : [],
    pinned_comment: to.pinned_comment ? from.pinned_comment : '', thumbnail_text: to.cover_text ? from.thumbnail_text : ''};
}
