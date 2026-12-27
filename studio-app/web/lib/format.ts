export const STATUS: Record<string, string> = {
  created: 'Just started', researching: 'Looking for footage', candidates_available: 'Results to check',
  awaiting_footage_approval: 'Pick your footage', rights_verification: 'Confirm permission',
  acquiring_footage: 'Downloading', analysing_footage: 'Studying the clip', script_generation: 'Ready for a script',
  editing: 'Editing', needs_framing_approval: 'Needs framing approval',
  awaiting_script_approval: 'Approve the script', awaiting_visuals: 'Add visuals', voiceover_generation: 'Ready for voiceover', rendering: 'Making the video',
  awaiting_final_approval: 'Approve the video', ready_to_publish: 'Ready to publish', published: 'Published',
  failed: 'Something went wrong', cancelled: 'Cancelled',
};

/** What to do next, in plain words. */
export const NEXT: Record<string, string> = {
  created: 'Search for real footage that fits your story.',
  researching: 'No results yet. Try different words, or import a file you may use.',
  candidates_available: 'Look through the results. Some need the creator\'s permission first.',
  awaiting_footage_approval: 'Watch the results and approve the clip you want.',
  rights_verification: 'Check the recorded permission and confirm it is true.',
  acquiring_footage: 'The clip is downloading. This page updates by itself.',
  analysing_footage: 'The clip is being studied. This page updates by itself.',
  script_generation: 'Ask Claude to write the narration, or write it yourself.',
  editing: 'Finish the cut, framing and subtitles, then make the video.',
  needs_framing_approval: 'Open Framing and check each shot. Approving it is optional.',
  awaiting_script_approval: 'Read the script and approve it.',
  awaiting_visuals: 'Add a picture or video for every scene.',
  voiceover_generation: 'Make the voiceover.',
  rendering: 'Make the video.',
  awaiting_final_approval: 'Watch the video and approve it.',
  ready_to_publish: 'Add a title and send it to YouTube.',
  published: 'Done. Your video is on YouTube.',
  failed: 'See the message below, then retry.',
  cancelled: 'Run the step again when you are ready.',
};

/** The next step for one video. Original formats start with the script, not a footage search. */
export function nextStep(s: {status: string; original?: boolean}): string {
  if (s.original && s.status === 'created') return 'Write the script and storyboard, or ask Claude to.';
  if (s.original && s.status === 'script_generation') return 'Write the script and give each scene a visual.';
  return NEXT[s.status];
}

/** The same for original formats: script, visuals, voice, video, YouTube. */
export const ORIGINAL_STEP: Record<string, number> = {
  created: 1, candidates_available: 2, awaiting_footage_approval: 2, rights_verification: 2, acquiring_footage: 2,
  analysing_footage: 2, script_generation: 1, editing: 3, needs_framing_approval: 3, awaiting_visuals: 2, awaiting_script_approval: 1, voiceover_generation: 3,
  rendering: 4, awaiting_final_approval: 4, ready_to_publish: 5, published: 6,
};

/** Where each state sits among the six steps of a video (1 = find footage). */
export const STEP: Record<string, number> = {
  created: 1, researching: 1, candidates_available: 1, awaiting_footage_approval: 1, rights_verification: 1,
  acquiring_footage: 2, analysing_footage: 2, script_generation: 3, editing: 3, needs_framing_approval: 3, awaiting_visuals: 3, awaiting_script_approval: 3, voiceover_generation: 4,
  rendering: 5, awaiting_final_approval: 5, ready_to_publish: 6, published: 7,
};

/** Claude's tool calls, said the way a person would. */
export const TOOL: Record<string, string> = {
  search_footage: 'Searched for footage', search_scene_footage: 'Searched for each scene', preview_candidates: 'Looked at the results', reject_candidate: 'Set a result aside', search_story_footage: 'Searched for footage', get_video_metadata: 'Looked at a result',
  inspect_video_source: 'Checked where a clip came from', check_usage_rights: 'Checked usage rights',
  register_permission: 'Recorded a permission', acquire_footage: 'Downloaded footage', analyse_video: 'Studied a clip',
  get_video_frames: 'Looked at the frames', record_video_observations: 'Noted what is in a clip', create_story: 'Started a video', update_story: 'Changed the video settings',
  generate_narration_script: 'Prepared to write a script', update_script: 'Wrote the script', approve_script: 'Recorded your script approval',
  preview_voiceover: 'Made a voice sample', generate_voiceover: 'Made the voiceover', create_video_project: 'Set up the edit',
  assemble_short: 'Assembled the timeline', render_video: 'Started the video', get_render_result: 'Reviewed the video',
  generate_youtube_metadata: 'Wrote the title and description', prepare_youtube_upload: 'Checked it is ready to upload',
  publish_to_youtube: 'Sent a video to YouTube',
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

/** How an upload is going, in plain words: "412 of 1,024 MB (40%) · 9 MB/s · about 1 min left". */
export function sending(sent: number, total: number, ms: number): {percent: number; text: string} {
  const mb = (n: number) => (n / 1048576).toLocaleString('en', {maximumFractionDigits: n < 10485760 ? 1 : 0});
  const percent = total > 0 ? Math.min(100, Math.floor((sent / total) * 100)) : 0;
  const rate = ms > 1500 && sent > 0 ? sent / (ms / 1000) : 0;       // bytes a second, once there is enough to go on
  const left = rate ? Math.ceil((total - sent) / rate) : 0;
  const wait = !rate || sent >= total ? '' : left < 60 ? ` · ${left < 10 ? 'a few seconds' : `about ${left} s`} left` : ` · about ${Math.ceil(left / 60)} min left`;
  return {percent, text: `${mb(sent)} of ${mb(total)} MB (${percent}%)${rate ? ` · ${mb(rate)} MB/s` : ''}${wait}`};
}

const KIND: Record<string, string> = {
  render: 'Making the video', reframe: 'Choosing the framing', frame: 'Picking the picture', moments: 'Finding the best moments',
  analysis: 'Studying the video', analyse: 'Studying the video', transcribe: 'Writing out what is said', voiceover: 'Making the voiceover',
  download: 'Downloading', acquire: 'Downloading', publish: 'Sending to YouTube', upload: 'Sending to YouTube',
};
/** A task name a person would use. Unknown kinds are shown as they are, readable. */
export function kindName(kind: string): string { return KIND[kind] || kind.replace(/[_-]/g, ' ').replace(/^./, c => c.toUpperCase()); }

/** How long a task took, or has been running: "45 s", "3 min 20 s". */
export function took(start?: string | null, end?: string | null, now: number = Date.now()): string {
  if (!start) return '';
  const zone = (iso: string) => new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`).getTime();
  const sec = Math.max(0, Math.round(((end ? zone(end) : now) - zone(start)) / 1000));
  if (sec < 60) return `${sec} s`;
  if (sec < 3600) return `${Math.floor(sec / 60)} min ${sec % 60} s`;
  return `${Math.floor(sec / 3600)} h ${Math.floor((sec % 3600) / 60)} min`;
}

/** A watch link for a stored video id, or "" for a video marked as posted elsewhere ("manual"). */
export function watchLink(videoId?: string | null): string {
  return videoId && /^[A-Za-z0-9_-]{11}$/.test(videoId) ? `https://youtu.be/${videoId}` : '';
}
