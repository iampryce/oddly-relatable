// The faces (expression heads) of a saved character: what the dashboard shows, in plain words (owner's UX standard:
// one plain status, the price on the button, a confirm click before anything spends money).
export type HeadsJob = {id: number; status: string; progress: {done?: number; total?: number; expression?: string; spent?: number}; error: string};
export type HeadsView = {
  character: number; name: string; expressions: string[]; have: string[]; ready: boolean; price_usd: number;
  per_image: {expression: string; refs: number; usd: number}[]; spent_usd: number; cap_usd: number; over_cap: boolean; model: string;
  job: HeadsJob | null; images: Record<string, string>;
};

export const fmtUsd = (n: number) => `$${n.toFixed(2)}`;
const running = (v: HeadsView) => !!v.job && (v.job.status === 'queued' || v.job.status === 'running');

// One plain status line.
export function headsStatus(v: HeadsView): string {
  if (running(v)) {
    const p = v.job!.progress || {};
    return p.total ? `Making faces: ${p.done || 0} of ${p.total} done…` : 'Making faces… starting';
  }
  if (v.job && v.job.status === 'failed') return 'Something went wrong while making the faces';
  if (v.ready) return `All ${v.expressions.length} faces are ready`;
  if (!v.have.length) return 'No faces yet: this character shows the plain drawn face';
  return `${v.have.length} of ${v.expressions.length} faces made`;
}

// The one main button: what it says (with the price) and whether it can be pressed.
export function headsButton(v: HeadsView): {label: string; disabled: boolean; why: string} {
  if (v.ready) return {label: 'Faces ready', disabled: true, why: ''};
  if (running(v)) return {label: 'Making faces…', disabled: true, why: 'Already running; this page updates by itself.'};
  const all = v.per_image.length === v.expressions.length;
  const label = `Make ${all ? `the ${v.expressions.length} faces` : `the ${v.per_image.length} missing faces`} · ${fmtUsd(v.price_usd)}`;
  if (v.over_cap) {
    return {label, disabled: true, why: `This would pass the ${fmtUsd(v.cap_usd)} limit for one character (${fmtUsd(v.spent_usd)} already spent).`};
  }
  return {label, disabled: false, why: ''};
}

// What the confirm step says before any money is spent.
export function headsConfirmText(v: HeadsView): string {
  return `This will spend ${fmtUsd(v.price_usd)} (${v.per_image.length} images). So far this character has used ${fmtUsd(v.spent_usd)} of its ${fmtUsd(v.cap_usd)} limit.`;
}

// A failed job or a refused request, as a sentence that says what to do.
export function headsErrorText(message: string): string {
  if (/cap/i.test(message) && /character/i.test(message)) return `${message} Nothing was spent.`;
  if (/not configured|credentials|api key/i.test(message)) return `${message} Add the WaveSpeed key in Settings, then try again.`;
  return `${message} Nothing is charged for a failed image; press the button again to continue from where it stopped.`;
}
