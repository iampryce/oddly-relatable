/** What needs the owner, in the order they should do it. Only the owner's own decisions are listed. */
export type Story = {id: number; title: string; status: string};

const ASK: Record<string, string> = {
  awaiting_final_approval: 'Watch and approve the video',
  needs_framing_approval: 'Check the framing',
  awaiting_script_approval: 'Read and approve the script',
  rights_verification: 'Confirm permission for the footage',
  awaiting_footage_approval: 'Pick your footage',
  awaiting_visuals: 'Add the pictures',
  ready_to_publish: 'Add a title and send it to YouTube',
  failed: 'Something went wrong. See what happened',
};
const ORDER = Object.keys(ASK);

export function needsYou(stories: Story[]): {id: number; title: string; status: string; ask: string}[] {
  return stories
    .filter(s => s.status in ASK)
    .map(s => ({id: s.id, title: s.title, status: s.status, ask: ASK[s.status]}))
    .sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
}

/** Jobs that failed and have not been run again since (a newer job of the same kind for the same video). */
export function failedJobs<T extends {id: number; kind: string; status: string; project_id?: number | null}>(jobs: T[]): T[] {
  return jobs.filter(j => j.status === 'failed' && !jobs.some(o => o.id > j.id && o.kind === j.kind && o.project_id === j.project_id));
}

export type Group = 'all' | 'needs' | 'working' | 'ready' | 'posted';
export const GROUPS: [Group, string][] = [['all', 'All'], ['needs', 'Needs you'], ['working', 'In progress'], ['ready', 'Ready'], ['posted', 'Posted']];

/** Which filter a video belongs to. "Ready" means finished and waiting to be sent to YouTube. */
export function groupOf(status: string): Exclude<Group, 'all'> {
  if (status === 'published') return 'posted';
  if (status === 'ready_to_publish') return 'ready';
  if (status in ASK) return 'needs';
  return 'working';
}
