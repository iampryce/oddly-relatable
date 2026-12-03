// Kit studio: the plain words shown for a render and the beats of a story (docs/UX-STANDARD.md: no internal terms on screen).
export type KitRender = {id: number; version: number; kind: 'preview' | 'final'; format: string; status: 'queued' | 'running' | 'done' | 'failed';
  step: string; error: string; build_seconds: number | null; url: string; created_at: string};

export const FORMAT_LABEL: Record<string, string> = {landscape: 'Wide (YouTube)', shorts: 'Tall (Shorts)'};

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
