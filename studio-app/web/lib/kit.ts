// Kit studio: the plain words shown for a render and the beats of a story (docs/UX-STANDARD.md: no internal terms on screen).
export type KitRender = {id: number; version: number; kind: 'preview' | 'final'; format: string; status: 'queued' | 'running' | 'done' | 'failed';
  step: string; error: string; build_seconds: number | null; url: string; created_at: string};

export const FORMAT_LABEL: Record<string, string> = {landscape: 'Wide (YouTube)', shorts: 'Tall (Shorts)'};
export const PRESET_LABEL: Record<string, string> = {quiet_pride: 'Quiet pride', nervous: 'Nervous', heavy_tired: 'Heavy and tired', bouncy_joy: 'Bouncy joy'};

// the newest line of the build log, as one plain sentence with a rough share done
export function progressOf(r: Pick<KitRender, 'status' | 'step'>): {text: string; done: number} {
  if (r.status === 'queued') return {text: 'Waiting to start', done: 0};
  const s = r.step || '';
  if (s.startsWith('director')) return {text: 'Working out the movements', done: 0.08};
  if (s.startsWith('drawing')) return {text: 'Drawing the characters and the set', done: 0.15};
  if (s.startsWith('stacking')) return {text: 'Putting the two panels together', done: 0.85};
  if (s.startsWith('typing')) return {text: 'Adding the message', done: 0.9};
  if (s.startsWith('channel') || s.startsWith('mixing') || s.startsWith('finished')) return {text: 'Adding the end card and music', done: 0.95};
  return {text: 'Starting', done: 0.03};
}

export const previewsOf = (renders: KitRender[], version: number, format: string) =>
  renders.filter(r => r.kind === 'preview' && r.version === version && r.format === format);

// one plain status for the page, from the newest preview of the shown format (renders come newest first)
export function statusOf(renders: KitRender[], version: number, format: string): {text: string; tone: 'you' | 'busy' | 'ready' | 'bad'; button: string} {
  const [r] = previewsOf(renders, version, format);
  if (!r) return {text: 'Waiting for you: make a preview', tone: 'you', button: 'Make preview'};
  if (r.status === 'queued' || r.status === 'running') return {text: 'Making the preview', tone: 'busy', button: 'Making preview…'};
  if (r.status === 'failed') return {text: 'The preview did not finish', tone: 'bad', button: 'Try again'};
  return {text: 'Preview ready: watch it', tone: 'ready', button: 'Make preview again'};
}

// each beat as one line per panel: "walks to the pile, picks up, carries…" with repeats counted
export function beatLines(story: any): {beat: number; from: number; to: number; panels: {label: string; does: string}[]}[] {
  let at = 0;
  return (story?.beats || []).map((b: any, i: number) => {
    const from = at;
    at += b.seconds || 0;
    return {beat: i + 1, from, to: at, panels: (story.panels || []).map((p: any) => {
      const counts: [string, number][] = [];
      for (const st of b.steps?.[p.id] || []) {
        const word = String(st.action).replace(/_/g, ' ');
        const hit = counts.find(c => c[0] === word);
        if (hit) hit[1] += 1; else counts.push([word, 1]);
      }
      return {label: p.label || p.id, does: counts.map(([w, n]) => (n > 1 ? `${w} ×${n}` : w)).join(', ') || 'stands'};
    })};
  });
}

// ---------------------------------------------------------------- characters, acting and the story brief
export type Acting = {ex: number; anticip: number; squash: number; lag: number; breath: number; sway: number; hop_at: string; hop: number};
export type Character = {style: 'stick' | 'round'; hair: {style: string; colour: number[]} | null; head_scale: number; torso: number;
  shirt: number[] | null; skin: number[]; shoe: number[]; acting: Acting | null};

export const ACTING_DEFAULT: Acting = {ex: 1, anticip: 1, squash: 1, lag: 1, breath: 1, sway: 1, hop_at: 'proud_pose', hop: 46};
export const SKIN_DEFAULT = [244, 200, 160];
export const SHOE_DEFAULT = [60, 52, 84];

export const ACTING_SLIDERS: [keyof Acting, string, string, number][] = [
  ['ex', 'Exaggeration', 'How big everything below is', 2], ['anticip', 'Anticipation', 'A small crouch before each move', 1],
  ['squash', 'Squash and stretch', 'The body gives on impact', 1], ['lag', 'Follow-through', 'Head and hands settle late', 1],
  ['breath', 'Breathing', 'Chest moves while standing', 1]];
export const HAIR: [string, string][] = [['', 'Cap, as now'], ['messy', 'Messy'], ['spiky', 'Spiky'], ['bob', 'Bob'], ['buzz', 'Buzz'], ['bald', 'Bald']];
export const EXAGGERATION: Record<string, number> = {low: 0.6, medium: 1, high: 1.5};
export const BRIEF: [string, string, string][] = [
  ['story', 'Story', 'The moment, in one line'], ['emotion', 'Emotion', 'The one feeling of the whole video'],
  ['shape', 'Character shape', 'Stick, round, tall and thin…, one trait, hair, colours'], ['walk_tempo', 'Walk and tempo', 'e.g. heavy and slow, drags its feet'],
  ['signature_actions', 'Signature actions', '2 or 3 moves only this character does'], ['anticipation', 'Anticipation', 'What happens just before each main action'],
  ['secondary_action', 'Secondary action', 'The small gesture that shows the mood'], ['exaggeration', 'Exaggeration', ''], ['ending', 'Ending beat', 'Last held pose and the typed line']];

export const actorsOf = (story: any): {id: string; label: string}[] =>
  (story?.panels || []).map((p: any) => ({id: p.cast[0], label: p.label || p.cast[0]}));

export function characterOf(story: any, actor: string): Character {
  const a = story?.kit?.actors?.[actor] || {};
  return {style: a.style || 'stick', hair: a.hair || null, head_scale: a.head_scale ?? 1, torso: a.torso ?? 1, shirt: a.look?.shirt || null,
    skin: a.skin || SKIN_DEFAULT, shoe: a.shoe || SHOE_DEFAULT, acting: a.acting ? {...ACTING_DEFAULT, ...a.acting} : null};
}

// what is sent to save: skin and shoes only matter for the round body
export function characterBody(c: Character) {
  return {...c, skin: c.style === 'round' ? c.skin : null, shoe: c.style === 'round' ? c.shoe : null};
}

export const toHex = (rgb: number[] | null) => '#' + (rgb || [255, 255, 255]).map(v => v.toString(16).padStart(2, '0')).join('');
export const fromHex = (hex: string) => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));

export function characterLine(c: Character): string {
  const hair = c.hair ? `${c.hair.style} hair` : 'cap';
  return `${c.style} body, ${hair}, acting ${c.acting ? `on (${c.acting.ex.toFixed(1)}×)` : 'off'}`;
}
