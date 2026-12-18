export const STATUS: Record<string, string> = {
  created: 'Created', researching: 'Researching', candidates_available: 'Candidates available',
  awaiting_footage_approval: 'Awaiting footage approval', rights_verification: 'Rights verification',
  acquiring_footage: 'Acquiring footage', analysing_footage: 'Analysing footage', script_generation: 'Ready for script',
  awaiting_script_approval: 'Awaiting script approval', voiceover_generation: 'Voiceover', rendering: 'Rendering',
  awaiting_final_approval: 'Awaiting final approval', ready_to_publish: 'Ready to publish', published: 'Published',
  failed: 'Failed', cancelled: 'Cancelled',
};

export function tone(status: string): 'good' | 'bad' | 'busy' | 'warn' | 'muted' {
  if (/fail|prohibited|revoked|error|cancel/.test(status)) return 'bad';
  if (/awaiting|permission_required|scheduled|rights_verification/.test(status)) return 'warn';
  if (/running|rendering|uploading|working|research|queued|acquiring|analysing|voiceover|generation/.test(status)) return 'busy';
  if (/completed|done|published|ready_to_publish|allowed|licensed|own|permission$|approved/.test(status)) return 'good';
  return 'muted';
}

export function clock(seconds?: number | null): string {
  if (!seconds && seconds !== 0) return '—';
  const s = Math.round(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function when(iso?: string | null): string {
  if (!iso) return '—';
  // The database stores UTC; SQLite drops the zone, so add it back.
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
  return d.toLocaleString(undefined, {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'});
}
