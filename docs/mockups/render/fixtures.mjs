// SAMPLE DATA for the static mockups (docs/mockups/). Hand-made, like tests/fixtures/voiced/sample-*.txt: not a real
// project, not real ChatGPT answers. Keys are the API paths the screens ask for.
const T = '2026-12-13T09:30:00Z';

// Simple placeholder pictures (SVG): a stick figure or a set, with the word "sample" on it.
export function pic(label, kind = 'figure', w = 540, h = 960, hue = 30) {
  const bg = `hsl(${hue} 35% 92%)`;
  const body = kind === 'set'
    ? `<rect x="0" y="${h * 0.62}" width="${w}" height="${h * 0.38}" fill="hsl(${hue} 25% 78%)"/><rect x="${w * 0.12}" y="${h * 0.2}" width="${w * 0.3}" height="${h * 0.25}" fill="#fff" stroke="#333" stroke-width="6"/><rect x="${w * 0.55}" y="${h * 0.45}" width="${w * 0.33}" height="${h * 0.17}" fill="hsl(${hue} 30% 60%)" stroke="#333" stroke-width="6"/>`
    : `<circle cx="${w / 2}" cy="${h * 0.3}" r="${w * 0.17}" fill="#fff" stroke="#222" stroke-width="7"/><circle cx="${w * 0.45}" cy="${h * 0.29}" r="9"/><circle cx="${w * 0.55}" cy="${h * 0.29}" r="9"/><path d="M${w * 0.44} ${h * 0.34} q${w * 0.06} 18 ${w * 0.12} 0" stroke="#222" stroke-width="6" fill="none"/><line x1="${w / 2}" y1="${h * 0.39}" x2="${w / 2}" y2="${h * 0.66}" stroke="#222" stroke-width="8"/><line x1="${w / 2}" y1="${h * 0.46}" x2="${w * 0.3}" y2="${h * 0.58}" stroke="#222" stroke-width="8"/><line x1="${w / 2}" y1="${h * 0.46}" x2="${w * 0.7}" y2="${h * 0.56}" stroke="#222" stroke-width="8"/><line x1="${w / 2}" y1="${h * 0.66}" x2="${w * 0.38}" y2="${h * 0.86}" stroke="#222" stroke-width="8"/><line x1="${w / 2}" y1="${h * 0.66}" x2="${w * 0.62}" y2="${h * 0.86}" stroke="#222" stroke-width="8"/>`;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect width="100%" height="100%" fill="${bg}"/>${body}<text x="${w / 2}" y="${h * 0.96}" font-family="sans-serif" font-size="${w * 0.07}" text-anchor="middle" fill="#555">${label} · sample</text></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

const file = (name, url, type = 'image/png', size = 812000, at = T) => ({name, size, type, added_at: at, url});
const ref = (id, name, kind, hue) => ({id, name, kind, position: id, picture: file(`${name.toLowerCase().replace(/ /g, '-')}.png`, pic(name, kind === 'set' ? 'set' : 'figure', 540, 540, hue), 'image/png', 640000, `2026-12-12T18:1${id}:00Z`), archived: false, replaced: 0});
const REFS = [ref(1, 'Kay', 'character', 20), ref(2, 'Rob', 'character', 200), ref(3, 'Flat living room', 'set', 40)];
// Milestone 3 sample characters: Kay locked with her own recording, Rob unlocked with a library voice, the set locked.
Object.assign(REFS[0], {description: 'Red cap, green torso, small backpack', locked: true, locked_at: T,
  voice: {source: 'upload', name: 'kay-voice.m4a', size: 410000, type: 'audio/mp4', added_at: T, url: 'sample-kay-voice.m4a'}});
Object.assign(REFS[1], {description: 'Grey beanie, blue torso', locked: false, locked_at: null,
  voice: {source: 'library', id: 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6', label: 'Dry slow male (sample)', gender: 'him', description: 'Calm, deadpan, low pitch'}});
Object.assign(REFS[2], {description: '', locked: true, locked_at: T, voice: null});
// Follow-on sample: what a Step 1 paste gives (role, headwear, accessories, torso colour, sheet prompt), word for word.
Object.assign(REFS[0], {role: 'Speaker', headwear: 'Red cap', accessories: 'Small backpack', torso_colour: 'Green', sheet_prompt: ''});
Object.assign(REFS[1], {role: 'Listener', headwear: 'Grey beanie', accessories: 'None', torso_colour: 'Blue',
  sheet_prompt: 'Full-body character sheet of Rob, a stick figure with a bare round head, grey beanie and blue torso, front view, plain white background. (Sample text.)'});
Object.assign(REFS[2], {role: '', headwear: '', accessories: '', torso_colour: '',
  sheet_prompt: 'Wide master shot of a small flat living room: grey sofa, low table, window on the left, warm evening light. (Sample text.)'});

const shot = (n, o) => ({
  number: n, start_s: (n - 1) * 3, end_s: n * 3, seconds: 3, speaker: 'Kay', line: '', image_prompt: '', video_prompt: '', refs: [],
  extra: {}, status: 'todo', status_label: 'To do', status_text: 'To do: add the picture', image: null, clip: null, notes: '', flags: [],
  archived: false, approved_at: null, ...o,
});

export const SHOTS = [
  shot(1, {speaker: 'Kay', line: '"Who moved my plant?"', status: 'approved', status_label: 'Approved', status_text: 'Approved',
    image_prompt: 'Stickman Kay stands by an empty window sill, hands on hips, medium shot, 9:16.',
    video_prompt: '0–3 s: Kay turns to the camera, eyebrows up. Static camera. Kay says: "Who moved my plant?"',
    refs: ['Kay', 'Flat living room'], image: file('shot01.png', pic('Shot 01', 'figure', 540, 960, 20), 'image/png', 812000, '2026-12-12T19:02:00Z'), clip: file('shot01.mp4', 'sample-shot01.mp4', 'video/mp4', 4200000, '2026-12-12T21:40:00Z'), approved_at: T}),
  shot(2, {speaker: 'Rob', line: '"It looked thirsty."', status: 'clip_ready', status_label: 'Clip ready', status_text: 'Clip ready: check it, then Looks good or Redo',
    image_prompt: 'Stickman Rob on the sofa holding a watering can, close-up, 9:16.',
    video_prompt: '0–3 s: Rob shrugs and lifts the can. Slow push-in. Rob says: "It looked thirsty."',
    refs: ['Rob', 'Flat living room'], image: file('shot02.png', pic('Shot 02', 'figure', 540, 960, 200), 'image/png', 812000, '2026-12-12T19:10:00Z'), clip: file('shot02.mp4', 'sample-shot02.mp4', 'video/mp4', 3900000, '2026-12-13T08:55:00Z')}),
  shot(3, {speaker: 'Kay', line: '"It\'s plastic, Rob."', status: 'image_ready', status_label: 'Image ready', status_text: 'Image ready: add the clip',
    image_prompt: 'Kay and Rob side by side, Kay pointing at a dripping plastic plant, two-shot, 9:16.',
    video_prompt: '0–3 s: Kay points, water drips from the pot. Static camera. Kay says: "It\'s plastic, Rob."',
    refs: ['Kay', 'Rob', 'Flat living room'], image: file('shot03.png', pic('Shot 03', 'figure', 540, 960, 120))}),
  shot(4, {speaker: 'Rob', line: 'Then why does it have a watering schedule on the fridge, Kay?', status: 'todo',
    image_prompt: 'Rob pointing at a note on the fridge door, medium shot, 9:16.', video_prompt: '',
    refs: ['Rob', 'Kitchen'],
    flags: [{kind: 'fast', message: 'The line is too fast for the shot: 11 words in 3 s (3.7 a second; at most 2.5). Ask ChatGPT for a shorter line or a longer shot.'},
      {kind: 'no_video_prompt', message: 'No video prompt yet: ask ChatGPT for it.'},
      {kind: 'no_picture', message: 'Kitchen has no picture yet: add it on the References page.', name: 'Kitchen'}]}),
];

const counts = {shots: 4, approved: 1, images: 3, clips: 2, flagged: 1};
export const PROJECT = {
  id: 1, title: 'Sample: The plastic plant', notes: 'Two flatmates, one plant, 12 seconds. (Sample notes.)', step: 'shots', archived: false,
  created_at: '2026-12-12T18:00:00Z', updated_at: T, status: {tone: 'warn', text: 'Waiting for you: 3 of 4 shots to finish'}, counts,
  shots: SHOTS, archived_shots: [{number: 5, line: 'Kay: "Fine. I\'ll water the fridge."'}], references: REFS, missing_references: ['Kitchen'], pastes: 2,
  last_paste: {id: 2, at: T, added: [4], updated: [2], unchanged: [], archived_updated: [], found: 2,
    flags: [{kind: 'outside', message: 'Text outside any shot was not used.', raw: 'next'}]},
};
export const NEW_PROJECT = {
  ...PROJECT, id: 2, title: 'Sample: The gym card', notes: 'Gym receptionist, one card that will not scan. (Sample notes.)', step: 'paste',
  shots: [], archived_shots: [], references: [], missing_references: [], pastes: 1,
  counts: {shots: 0, approved: 0, images: 0, clips: 0, flagged: 0}, status: {tone: 'warn', text: "Waiting for you: paste ChatGPT's answer"},
  last_paste: {id: 1, at: T, added: [], updated: [], unchanged: [], found: 0,
    flags: [{kind: 'number', message: "'Shot 3a' is not a plain shot number (1, 2, 3 …). Ask ChatGPT to number the shots 1, 2, 3; nothing from this shot was used.",
      raw: 'Shot 3a (0:06 - 0:08)\nWho speaks: Ada\nSpoken line: Coffee first.\nImage prompt: Ada hugging a mug.'},
    {kind: 'unplaced', message: 'Shot 1: this text has no label, so it was not placed.', raw: 'This bit has no label and the parser must not guess where it goes.'}]},
};

export const SHOT3 = {
  ...SHOTS[2], prev: 2, next: 4, of: 4,
  references: [{name: 'Kay', ref: REFS[0]}, {name: 'Rob', ref: REFS[1]}, {name: 'Flat living room', ref: REFS[2]}],
  history: [{paste_id: 2, at: '2026-12-13T09:10:00Z', old: {line: '"It is plastic."'}}], files_history: [],
  audio_moment: '0:06 to 0:09, Rob\'s line "It is plastic."',
  start_expression: 'Kay: hopeful, eyebrows up.',
  primary_action: 'Rob taps the plant pot twice.',
  secondary_action: 'Kay\'s watering can tilts down slowly.',
  listener_reaction: 'Kay blinks twice and her smile drops.',
  acting_table: '| Time | Who | Face | Body |\n|---|---|---|---|\n| 0:06 | Rob | flat | taps the pot |\n| 0:08 | Kay | smile drops | can tilts down |\n(Sample text.)',
};

const text = (t, versions, source = 'typed', studio = false) => ({text: t, at: t ? T : null, source: t ? source : '', versions, studio_wide: studio});
export const TEXTS = {
  style_lock: text('Bare round heads. Identity comes from headwear, torso colour and accessories. No hair, ears or nose. Flat colours, thick black outline. (Sample text: this project\'s own lock.)', 2),
  acting_bible: text('ACTING BIBLE v3 (sample text)\n1. One clear expression per beat; change it on the word that causes it.\n2. The listener always reacts, smaller than the speaker.\n3. Hold the last expression for half a second before the cut.', 3),
  rules: text('Keep every shot under 4 seconds.\nNever show text on screen.\nKay always holds the watering can in her right hand.', 1),
  speakers: text('| Shot | Speaks | Listens |\n|---|---|---|\n| 1 | Kay | Rob |\n| 2 | Rob | Kay |\n| 3 | Rob | Kay |', 1, 'step1 paste'),
  opening_template: text('Hi. We are making a short stickman skit from a reference video. I will send the style lock next; keep it in every prompt. (Sample text.)', 1, 'typed', true),
};
const EMPTY_TEXTS = Object.fromEntries(Object.entries(TEXTS).map(([k, v]) => [k, {...text('', 0), studio_wide: v.studio_wide}]));

export const API = {
  '/explainer/shorts': [{id: 7, title: 'Sample: savers vs spenders', status: 'story', updated_at: '2026-12-12T20:00:00Z', created_at: '2026-12-12T19:00:00Z'}],
  '/episodes': [],
  '/from-video/projects': [PROJECT, NEW_PROJECT].map(({shots, references, last_paste, ...p}) => p),
  '/from-video/projects?archived=true': [{...PROJECT, id: 9, title: 'Sample: An old test list', archived: true, status: {tone: '', text: 'Archived'},
    counts: {shots: 2, approved: 0, images: 1, clips: 0}}],
  '/from-video/projects/1': PROJECT,
  '/from-video/projects/2': NEW_PROJECT,
  '/from-video/projects/1/shots/3': SHOT3,
  '/from-video/projects/1/pastes?n=2': [{id: 1, at: '2026-12-12T18:05:00Z', chars: 974, sha256: '', added: [1, 2, 3], updated: [], unchanged: [], flags: 2},
    {id: 2, at: T, chars: 661, sha256: '', added: [4], updated: [2], unchanged: [], flags: 1}],
  '/from-video/projects/2/pastes?n=1': [{id: 1, at: T, chars: 646, sha256: '', added: [], updated: [], unchanged: [], flags: 2}],
  '/from-video/projects/1/texts': TEXTS,
  '/from-video/projects/2/texts': EMPTY_TEXTS,
  '/from-video/style-lock': {text: 'Bare round heads. Identity comes from headwear, torso colour and accessories. No hair, ears or nose. (Sample text: the owner edits it.)'},
  '/from-video/voice-library': [{id: 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6', label: 'Dry slow male (sample)', gender: 'him', description: 'Calm, deadpan, low pitch'},
    {id: 'b1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6', label: 'Bright quick female (sample)', gender: 'her', description: 'Warm, fast'}],
  '/from-video/projects/1/refs?archived=true': [{...ref(4, 'Old sofa', 'set', 90), archived: true}],
  '/from-video/projects/2/refs?archived=true': [],
};
