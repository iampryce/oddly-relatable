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

// M4a sample: each reference points at a version in the shared Library.
const refLib = (gid, item_id, version_id, number, status, versions, newer_locked = [], newer_drafts = []) =>
  ({gid, item_id, version_id, number, status, versions, newer_locked, newer_drafts});
REFS[0].library = refLib('chr_3f9a21c0', 1, 11, 1, 'locked', 2, [], [2]);
REFS[1].library = refLib('chr_8b04d7e2', 2, 21, 1, 'draft', 1);
REFS[2].library = refLib('set_51c0aa93', 4, 41, 1, 'locked', 1);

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
  shot(2, {speaker: 'Rob', line: '"It looked thirsty."', status: 'clip_ready', status_label: 'Clip ready', status_text: 'Clip ready: check it, then Approve or Redo',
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
  // M4a: prompts as ChatGPT writes them: the style lock first, then the prefix on its own line, then the shot text. The image
  // prompt has its prefix line and passes; the video prompt is missing its line, so the card warns (the prompt is not changed).
  image_prompt: 'Bare round heads. Identity comes from headwear, torso colour and accessories. Flat colours, thick black outline. (Sample style lock.)\n'
    + 'One single still frame, one picture only, no panels, no borders, no storyboard.\n'
    + 'Kay and Rob side by side, Kay pointing at a dripping plastic plant, two-shot, 9:16.',
  video_prompt: 'Bare round heads. Identity comes from headwear, torso colour and accessories. Flat colours, thick black outline. (Sample style lock.)\n'
    + '0–3 s: Kay points, water drips from the pot. Static camera. Kay says: "It\'s plastic, Rob."',
  // P2: what Download references gives for this shot (Rob's version is still a draft)
  references_zip: {files: [{file: '1 Kay.png', name: 'Kay', kind: 'character', draft: false}, {file: '2 Rob.png', name: 'Rob', kind: 'character', draft: true},
    {file: '3 Set - Flat living room.png', name: 'Flat living room', kind: 'set', draft: false}], missing: [], drafts: ['Rob']},
  prefix_warnings: ["Video prompt is missing the video prefix line: “Animate the supplied start frame exactly as drawn, keeping every character's design, face, colours and the room unchanged.”"],
  references: [{name: 'Kay', ref: REFS[0]}, {name: 'Rob', ref: REFS[1]}, {name: 'Flat living room', ref: REFS[2]}],
  history: [{paste_id: 2, at: '2026-12-13T09:10:00Z', old: {line: '"It is plastic."'}}], files_history: [],
  audio_moment: '0:06 to 0:09, Rob\'s line "It is plastic."',
  start_expression: 'Kay: hopeful, eyebrows up.',
  primary_action: 'Rob taps the plant pot twice.',
  secondary_action: 'Kay\'s watering can tilts down slowly.',
  listener_reaction: 'Kay blinks twice and her smile drops.',
  acting_table: '| Time | Who | Face | Body |\n|---|---|---|---|\n| 0:06 | Rob | flat | taps the pot |\n| 0:08 | Kay | smile drops | can tilts down |\n(Sample text.)',
};

// M4a sample: the shared acting bible (Library), approved versions pinned per project.
const BIBLE_1 = 'ACTING BIBLE v1 (sample text)\n1. One clear expression per beat.\n2. The listener always reacts.';
const BIBLE_2 = 'ACTING BIBLE v2 (sample text)\n1. One clear expression per beat; change it on the word that causes it.\n2. The listener always reacts, smaller than the speaker.\n3. Hold the last expression for half a second before the cut.';
const BIBLE_3 = BIBLE_2.replace('v2', 'v3') + '\n4. Blink before a big reaction, never during the line.';
export const BIBLE = [
  {id: 31, number: 1, text: BIBLE_1, at: '2026-12-10T10:00:00Z', approved_at: '2026-12-10T10:05:00Z', source: 'pasted', used_by: [{id: 9, title: 'Sample: An old test list'}]},
  {id: 32, number: 2, text: BIBLE_2, at: '2026-12-12T17:00:00Z', approved_at: '2026-12-12T17:02:00Z', source: 'pasted', used_by: [{id: 1, title: 'Sample: The plastic plant'}]},
  {id: 33, number: 3, text: BIBLE_3, at: T, approved_at: null, source: 'pasted', used_by: []},
];
// P2 sample: shot 1 is approved, so Next shot is the main button
export const SHOT1 = {
  ...SHOTS[0], prev: null, next: 2, of: 4, prefix_warnings: [],
  references: [{name: 'Kay', ref: REFS[0]}, {name: 'Flat living room', ref: REFS[2]}], history: [], files_history: [],
  references_zip: {files: [{file: '1 Kay.png', name: 'Kay', kind: 'character', draft: false},
    {file: '2 Set - Flat living room.png', name: 'Flat living room', kind: 'set', draft: false}], missing: [], drafts: []},
};

const text = (t, versions, source = 'typed', studio = false) => ({text: t, at: t ? T : null, source: t ? source : '', versions, studio_wide: studio});
export const TEXTS = {
  style_lock: text('Bare round heads. Identity comes from headwear, torso colour and accessories. No hair, ears or nose. Flat colours, thick black outline. (Sample text: this project\'s own lock.)', 2),
  acting_bible: text('ACTING BIBLE v3 (sample text)\n1. One clear expression per beat; change it on the word that causes it.\n2. The listener always reacts, smaller than the speaker.\n3. Hold the last expression for half a second before the cut.', 3),
  rules: text('Keep every shot under 4 seconds.\nNever show text on screen.\nKay always holds the watering can in her right hand.', 1),
  speakers: text('| Shot | Speaks | Listens |\n|---|---|---|\n| 1 | Kay | Rob |\n| 2 | Rob | Kay |\n| 3 | Rob | Kay |', 1, 'step1 paste'),
  opening_template: text('Hi. We are making a short stickman skit from a reference video. I will send the style lock next; keep it in every prompt. (Sample text.)', 1, 'typed', true),
  image_prefix: text('One single still frame, one picture only, no panels, no borders, no storyboard.', 1, 'owner 2026-12-13', true),
  video_prefix: text("Animate the supplied start frame exactly as drawn, keeping every character's design, face, colours and the room unchanged.", 1, 'owner 2026-12-13', true),
};
TEXTS.acting_bible = {...TEXTS.acting_bible, pinned: BIBLE[1], approved: [{id: 31, number: 1}, {id: 32, number: 2}]};
const EMPTY_TEXTS = Object.fromEntries(Object.entries(TEXTS).map(([k, v]) => [k, {...text('', 0), studio_wide: v.studio_wide}]));
EMPTY_TEXTS.image_prefix = TEXTS.image_prefix; EMPTY_TEXTS.video_prefix = TEXTS.video_prefix;   // shared, never empty
EMPTY_TEXTS.acting_bible = {...EMPTY_TEXTS.acting_bible, pinned: null, approved: [{id: 31, number: 1}, {id: 32, number: 2}]};

// M4a sample library: versions of characters and sets shared by every project.
const ver = (id, number, status, o = {}) => ({id, number, status, locked: status === 'locked', locked_at: status === 'locked' ? '2026-12-12T18:30:00Z' : null,
  created_at: '2026-12-12T18:20:00Z', source: 'moved from project', picture: null, replaced: 0, voice: null, angles: [], edits: 0,
  description: '', headwear: '', accessories: '', torso_colour: '', sheet_prompt: '', set_notes: '', ...o});
const used = (pid, title, rid, name, version, project_archived = false) => ({project_id: pid, title, ref_id: rid, name, version, project_archived});
const KAY_V1 = ver(11, 1, 'locked', {picture: REFS[0].picture, voice: REFS[0].voice, description: REFS[0].description, headwear: 'Red cap',
  accessories: 'Small backpack', torso_colour: 'Green', angles: [{id: 1, label: 'Side view', archived: false, picture: file('kay-side.png', pic('Kay side', 'figure', 540, 540, 20))},
    {id: 2, label: 'Back view', archived: false, picture: file('kay-back.png', pic('Kay back', 'figure', 540, 540, 25))}]});
const KAY_V2 = ver(12, 2, 'draft', {...KAY_V1, id: 12, number: 2, status: 'draft', locked: false, locked_at: null, source: 'step1 paste',
  created_at: T, accessories: 'Small backpack, yellow scarf', edits: 1});
const ROB_V1 = ver(21, 1, 'draft', {picture: REFS[1].picture, voice: REFS[1].voice, description: REFS[1].description, headwear: 'Grey beanie',
  accessories: 'None', torso_colour: 'Blue', sheet_prompt: REFS[1].sheet_prompt});
const ADA_V1 = ver(31, 1, 'locked', {picture: file('ada.png', pic('Ada', 'figure', 540, 540, 300)), headwear: 'Purple headband', accessories: 'Lanyard',
  torso_colour: 'Orange', source: 'typed'});
const FLAT_V1 = ver(41, 1, 'locked', {picture: REFS[2].picture, set_notes: 'Grey sofa, low table, window on the left. (Sample text.)'});
const KITCHEN_V1 = ver(51, 1, 'draft', {source: 'step1 paste', sheet_prompt: 'Small kitchen, white fridge on the right, note on the door. (Sample text.)'});
const item = (id, gid, kind, name, all, used_by, o = {}) => {
  const locked = all.filter(v => v.locked).map(v => v.number);
  const newest = all[all.length - 1];
  return {id, gid, kind, name, archived: false, versions: all.length, newest_locked: locked.length ? Math.max(...locked) : null,
    newest: newest.number, drafts: all.filter(v => !v.locked).map(v => v.number), picture: newest.picture, used_by, ...o};
};
export const ITEMS = [
  item(1, 'chr_3f9a21c0', 'character', 'Kay', [KAY_V1, KAY_V2], [used(1, 'Sample: The plastic plant', 1, 'Kay', 1)]),
  item(2, 'chr_8b04d7e2', 'character', 'Rob', [ROB_V1], [used(1, 'Sample: The plastic plant', 2, 'Rob', 1)]),
  item(3, 'chr_c2e6f019', 'character', 'Ada', [ADA_V1], [used(2, 'Sample: The gym card', 7, 'Ada', 1)]),
  item(4, 'set_51c0aa93', 'set', 'Flat living room', [FLAT_V1], [used(1, 'Sample: The plastic plant', 3, 'Flat living room', 1)]),
  item(5, 'set_0d7e4b26', 'set', 'Kitchen', [KITCHEN_V1], []),
];
// versions oldest first here; the item page gets them newest first, as the API sends them
const ITEM_VERSIONS = {1: [KAY_V1, KAY_V2], 2: [ROB_V1], 3: [ADA_V1], 4: [FLAT_V1], 5: [KITCHEN_V1]};

// M4a sample: a new project after its Step 1 paste. "Kay" is already in the library, so the chat asks; nothing is linked by guess.
export const STEP1_PROJECT = {
  ...NEW_PROJECT, id: 3, title: 'Sample: The lift button', notes: 'Two neighbours, one lift, a button pressed twice. (Sample notes.)', step: 'shots',
  status: {tone: 'warn', text: 'Waiting for you: one name is already in the library'},
  references: [{...ref(5, 'Mo', 'character', 260), picture: null, description: '', locked: false, locked_at: null, voice: null, role: 'Listener',
    headwear: 'Green bucket hat', accessories: 'Shopping bag', torso_colour: 'Brown', sheet_prompt: '', library: refLib('chr_6a1e93bd', 6, 61, 1, 'draft', 1)}],
  last_paste: {id: 3, at: T, added: [], updated: [], unchanged: [], found: 0, refs_drafts: [],
    flags: [{kind: 'library_match', name: 'Kay', ref_kind: 'character', raw: 'Kay — Speaker. Headwear: red cap. Torso: green. Accessories: small backpack.',
      message: 'Kay is already in the library. Use the library one, or make a new character with the same name? Nothing was linked by guess.',
      options: [{gid: 'chr_3f9a21c0', name: 'Kay', used_by: 1}]}]},
};

// M4b sample: prompt versions, the Copy log, what each picture and clip was made from, and the production snapshots.
const sha = c => c.repeat(64).slice(0, 64);
const vref = (version_id, gid, name, kind, number, locked) => ({version_id, gid, name, kind, number, locked});
const KAYV = vref(11, 'chr_3f9a21c0', 'Kay', 'character', 1, true), ROBV = vref(21, 'chr_8b04d7e2', 'Rob', 'character', 1, false);
const FLATV = vref(41, 'set_51c0aa93', 'Flat living room', 'set', 1, true);
const LIMIT = 'Made from records what you copied here and what the shot pointed to when you uploaded. The studio cannot see what you actually typed into Flow or Grok.';
Object.assign(SHOT3, {
  prompt_versions: {
    image: [{id: 7, number: 2, sha256: sha('b'), paste_id: 2, at: '2026-12-13T09:10:00Z', copies: 0},
            {id: 5, number: 1, sha256: sha('a'), paste_id: 1, at: '2026-12-12T18:05:00Z', copies: 2}],
    video: [{id: 6, number: 1, sha256: sha('c'), paste_id: 1, at: '2026-12-12T18:05:00Z', copies: 0}]},
  prompt_now: {image: {id: 7, number: 2, last_copied: 1}, video: {id: 6, number: 1, last_copied: null}},
  uploads: [
    {id: 3, kind: 'picture', attempt: 2, file: SHOT3.image, added_at: '2026-12-13T09:20:00Z', recorded: true, note: '', current: true,
     made_from: {prompt: {kind: 'image', id: 5, number: 1, sha256: sha('a')}, newest_prompt: 2, older_prompt: true, picture: null,
       characters: [KAYV, ROBV], sets: [FLATV], style_lock: {number: 2}, prefix: {kind: 'image_prefix', number: 1}}},
    {id: 2, kind: 'picture', attempt: 1, file: file('shot03-first.png', pic('Shot 03 first try', 'figure', 540, 960, 140)), added_at: '2026-12-12T19:30:00Z',
     recorded: false, note: 'made from: not recorded (uploaded before 2026-12-13)', current: false, made_from: null}],
  snapshots: [], approve_problem: 'Approve (add the clip first)', made_from_limit: LIMIT,
});
const FROZEN = (label, what, text, o = {}) => ({what, label, name: '', version: 1, field: '', text, sha256: sha('f'), ...o});
const SNAP = (id, number, at, o) => ({id, number, created_at: at, created_by: 'owner',
  style_lock: {number: 2}, acting_bible: {number: 2}, rules: {number: 1}, characters: [KAYV], sets: [FLATV],
  image_prompt: {number: 1}, video_prompt: {number: 1}, picture: {attempt: 1, file: SHOTS[0].image}, clip: {attempt: 1, file: SHOTS[0].clip},
  frozen: [FROZEN('Style lock v2', 'style_lock', TEXTS.style_lock.text, {version: 2}), FROZEN('Acting bible v2', 'acting_bible', BIBLE_2, {version: 2}),
    FROZEN('Rules v1', 'rules', TEXTS.rules.text), FROZEN('Kay v1 · headwear', 'character', 'Red cap', {name: 'Kay', field: 'headwear'}),
    FROZEN('Kay v1 · torso colour', 'character', 'Green', {name: 'Kay', field: 'torso_colour'}),
    FROZEN('Flat living room v1 · set notes', 'set', 'Grey sofa, low table, window on the left. (Sample text.)', {name: 'Flat living room', field: 'set_notes'}),
    FROZEN('Image prompt v1', 'image_prompt', SHOTS[0].image_prompt), FROZEN('Video prompt v1', 'video_prompt', SHOTS[0].video_prompt)], ...o});
Object.assign(SHOT1, {
  prompt_versions: {image: [{id: 1, number: 1, sha256: sha('d'), paste_id: 1, at: '2026-12-12T18:05:00Z', copies: 3}],
                    video: [{id: 2, number: 1, sha256: sha('e'), paste_id: 1, at: '2026-12-12T18:05:00Z', copies: 2}]},
  prompt_now: {image: {id: 1, number: 1, last_copied: 1}, video: {id: 2, number: 1, last_copied: 1}},
  uploads: [
    {id: 11, kind: 'clip', attempt: 2, file: SHOTS[0].clip, added_at: '2026-12-13T09:00:00Z', recorded: true, note: '', current: true,
     made_from: {prompt: {kind: 'video', id: 2, number: 1, sha256: sha('e')}, newest_prompt: 1, older_prompt: false, picture: {id: 10, attempt: 1, recorded: true},
       characters: [KAYV], sets: [FLATV], style_lock: {number: 2}, prefix: {kind: 'video_prefix', number: 1}}},
    {id: 10, kind: 'picture', attempt: 1, file: SHOTS[0].image, added_at: '2026-12-12T19:02:00Z', recorded: true, note: '', current: true,
     made_from: {prompt: {kind: 'image', id: 1, number: 1, sha256: sha('d')}, newest_prompt: 1, older_prompt: false, picture: null,
       characters: [KAYV], sets: [FLATV], style_lock: {number: 2}, prefix: {kind: 'image_prefix', number: 1}}}],
  snapshots: [SNAP(2, 2, '2026-12-13T13:02:00Z', {clip: {attempt: 2, file: SHOTS[0].clip}}), SNAP(1, 1, '2026-12-12T21:45:00Z', {acting_bible: {number: 1}})],
  approve_problem: '', made_from_limit: LIMIT,
});

// M4c sample: the reference pack (TEST ONLY, private). Peaks are made up here for the picture of the waveform.
const PEAKS = Array.from({length: 18 * 50}, (_, i) => Math.round(Math.abs(Math.sin(i / 7) * Math.sin(i / 53)) * 80 + (i % 50 < 4 ? 0 : 6)));
const SHEET = (n, a, b) => ({id: n, number: n, start_s: a, end_s: b, file: file(`contact-sheet-0${n}.jpg`, pic(`Contact sheet ${n} · 16 frames`, 'set', 760, 440, 60 + n * 40), 'image/jpeg', 182000)});
const TRANSCRIPT = 'KAY: Who moved my plant?\nROB: It looked thirsty.\nKAY: It\'s plastic, Rob.\n(Sample transcript, pasted.)';
export const REFERENCE = {
  label: 'Test only, private', sheet_label: 'Analysis only: for ChatGPT, never for Flow, WaveSpeed or Grok',
  cuts_label: 'Analysis only: automatic scene detection with ffmpeg. It can miss a cut or find one that is not there.',
  video: file('reference.mp4', 'sample-reference.mp4', 'video/mp4', 24800000), duration_s: 18.04, fps: 29.97, width: 1080, height: 1920, aspect: '9:16',
  audio: file('reference-audio.m4a', 'sample-reference-audio.m4a', 'audio/mp4', 290000), peaks: {per_second: 50, values: PEAKS},
  sheets: [SHEET(1, 0, 16), SHEET(2, 16, 18.04)],
  cuts: {threshold: 0.3, times: [3.03, 6.07, 11.2], made_at: T, scenes: [], text: 'Shot-cut list (analysis only: automatic scene detection with ffmpeg, threshold 0.3; it can miss a cut or find one that is not there)\n'
    + 'Reference video: reference.mp4, 0:18.0 long\n1. 0:00.0 – 0:03.0 (3.0 s)\n2. 0:03.0 – 0:06.1 (3.0 s)\n3. 0:06.1 – 0:11.2 (5.1 s)\n4. 0:11.2 – 0:18.0 (6.8 s)'},
  transcript: {text: TRANSCRIPT, at: T, source: 'pasted', versions: 2}, replaced: 0,
};
const EMPTY_REFERENCE = {label: REFERENCE.label, sheet_label: REFERENCE.sheet_label, cuts_label: REFERENCE.cuts_label, video: null, audio: null,
  sheets: [], cuts: null, peaks: null, transcript: {text: '', at: null, source: '', versions: 0}};

// M4d sample: frames (named master pictures shots share) and the project's voice track.
const FPIC1 = file('wide-living-room.png', pic('FRAME_01 Wide living room', 'set', 540, 960, 40), 'image/png', 790000, '2026-12-12T19:02:00Z');
const FPIC2 = file('plant-two-shot.png', pic('FRAME_02 Plant two-shot', 'figure', 540, 960, 120), 'image/png', 801000, '2026-12-13T09:20:00Z');
const brief = (id, number, name, locked, picture, used_by) => ({id, number, label: `FRAME_0${number}`, name, full_label: `FRAME_0${number} ${name}`,
  status: locked ? 'locked' : 'draft', locked, picture, locked_at: locked ? '2026-12-12T21:30:00Z' : null, archived: false, used_by});
const F1 = brief(1, 1, 'Wide living room', true, FPIC1, [1, 2]);
const F2 = brief(2, 2, 'Plant two-shot', false, FPIC2, [3]);
const F3 = brief(3, 3, 'Kitchen fridge', false, null, [4]);
export const FRAMES = {
  frames: [
    {...F1, prompt: {id: 1, number: 1, shot: 1, text: SHOTS[0].image_prompt, sha256: sha('d')}, replaced: 1, created_at: '2026-12-12T19:00:00Z', approve_problem: ''},
    {...F2, prompt: {id: 7, number: 2, shot: 3, text: 'Kay and Rob side by side, Kay pointing at a dripping plastic plant, two-shot, 9:16.', sha256: sha('b')},
     replaced: 0, created_at: '2026-12-13T09:18:00Z', approve_problem: ''},
    {...F3, prompt: {id: 9, number: 1, shot: 4, text: SHOTS[3].image_prompt, sha256: sha('9')}, replaced: 0, created_at: T,
     approve_problem: 'Approve this frame (add its picture first)'}],
  shots: SHOTS.map(s => ({number: s.number, line: s.line, frame_id: s.number <= 2 ? 1 : s.number === 3 ? 2 : 3})),
};
const FRAME_CHOICES = FRAMES.frames.map(f => ({id: f.id, full_label: f.full_label, locked: f.locked}));
SHOTS.forEach(s => { s.frame = s.number <= 2 ? F1 : s.number === 3 ? F2 : F3; if (s.number <= 2) s.image = FPIC1; if (s.number === 3) s.image = FPIC2; });
PROJECT.counts.frames = 3;
Object.assign(SHOT3, {image: FPIC2, frame: FRAMES.frames[1], frames: FRAME_CHOICES});
SHOT3.uploads[0] = {...SHOT3.uploads[0], file: FPIC2, frame: {id: 2, label: 'FRAME_02', full_label: 'FRAME_02 Plant two-shot', locked: false}};
SHOT3.references_zip = {...SHOT3.references_zip, files: [{file: '0 Start frame - FRAME_02 Plant two-shot.png', name: 'FRAME_02 Plant two-shot', kind: 'frame', draft: true},
  ...SHOT3.references_zip.files], drafts: ['FRAME_02 Plant two-shot', 'Rob']};
// Shot 2 shares FRAME_01 (approved) with shot 1: its picture is the frame's, Copy image prompt gives the frame's prompt.
export const SHOT2 = {
  ...SHOTS[1], prev: 1, next: 3, of: 4, prefix_warnings: [], image: FPIC1, frame: FRAMES.frames[0], frames: FRAME_CHOICES,
  references: [{name: 'Rob', ref: REFS[1]}, {name: 'Flat living room', ref: REFS[2]}], history: [], files_history: [],
  references_zip: {files: [{file: '0 Start frame - FRAME_01 Wide living room.png', name: 'FRAME_01 Wide living room', kind: 'frame', draft: false},
    {file: '1 Rob.png', name: 'Rob', kind: 'character', draft: true}, {file: '2 Set - Flat living room.png', name: 'Flat living room', kind: 'set', draft: false}],
    missing: [], drafts: ['Rob']},
  prompt_versions: {image: [{id: 3, number: 1, sha256: sha('3'), paste_id: 1, at: '2026-12-12T18:05:00Z', copies: 0}],
                    video: [{id: 4, number: 1, sha256: sha('4'), paste_id: 1, at: '2026-12-12T18:05:00Z', copies: 1}]},
  prompt_now: {image: {id: 3, number: 1, last_copied: 1}, video: {id: 4, number: 1, last_copied: 1}},
  frame_prompt: {id: 1, number: 1, shot: 1, text: SHOTS[0].image_prompt, sha256: sha('d'), frame: 'FRAME_01 Wide living room', last_copied: true},
  uploads: [
    {id: 21, kind: 'clip', attempt: 1, file: SHOTS[1].clip, added_at: '2026-12-13T08:55:00Z', recorded: true, note: '', current: true,
     frame: {id: 1, label: 'FRAME_01', full_label: 'FRAME_01 Wide living room', locked: true},
     made_from: {prompt: {kind: 'video', id: 4, number: 1, sha256: sha('4')}, newest_prompt: 1, older_prompt: false, picture: {id: 10, attempt: 1, recorded: true},
       characters: [ROBV], sets: [FLATV], style_lock: {number: 2}, prefix: {kind: 'video_prefix', number: 1}}}],
  snapshots: [], approve_problem: '', made_from_limit: LIMIT,
};

// M10a sample: Build full video. Project 1 has shots without an approved clip; project 4 is all approved, with two builds.
const VOICE = {label: 'Voice track: used only by Build full video, never as a generation reference',
  track: {...file('plastic-plant-voices.m4a', 'sample-voice.m4a', 'audio/mp4', 380000), sha256: sha('7'), seconds: 11.6},
  history: [{...file('plastic-plant-voices-take1.m4a', 'sample-voice-1.m4a', 'audio/mp4', 371000, '2026-12-12T20:00:00Z'), replaced_at: T}]};
const NOTE = "Hard cuts, 1080×1920, 30 fps. With the voice track, the track replaces the clips' own sound. A clip shorter than its shot stops the build.";
export const ASSEMBLY = {ready: false, button: 'Build full video (shots 02, 03 and 04 have no approved clip)', running: false, seconds: null, note: NOTE,
  lines: ['Shot 02: not approved yet', 'Shot 03: no clip', 'Shot 04: no clip'],
  shots: [1, 2, 3, 4].map(n => ({number: n, length: 3, snapshot_id: n === 1 ? 2 : null, problem: ''})), builds: [], voice: VOICE};
const piece = (shot, sid, cid, used, own) => ({shot, snapshot_id: sid, clip_upload_id: cid, clip_sha256: sha(String(shot)), clip_name: `shot0${shot}.mp4`,
  length_s: used, used_s: used, clip_seconds: own});
const BUILD = (id, number, at, audio) => ({id, number, status: 'done', error: '', file: file(`full-video-${number}.mp4`, 'sample-full.mp4', 'video/mp4', 9100000, at),
  sha256: sha(String(number + 4)), duration_s: 12.0, audio, created_by: 'owner', created_at: at, finished_at: at,
  pieces: [piece(1, 2, 11, 3, 3.2), piece(2, 5, 21, 3, 4.1), piece(3, 7, 31, 3, 3.0), piece(4, 9, 41, 3, 5.0)]});
export const ASSEMBLY_READY = {...ASSEMBLY, ready: true, button: 'Build full video · Free', lines: [], seconds: 12.0,
  builds: [BUILD(2, 2, '2026-12-13T14:20:00Z', {name: 'plastic-plant-voices.m4a', sha256: sha('7'), seconds: 11.6}), BUILD(1, 1, '2026-12-13T14:05:00Z', null)]};
export const PROJECT_READY = {...PROJECT, id: 4, title: 'Sample: The plastic plant (all approved)', status: {tone: 'good', text: 'All 4 shots approved'},
  counts: {shots: 4, approved: 4, images: 4, clips: 4, flagged: 0, frames: 3},
  shots: SHOTS.map(s => ({...s, status: 'approved', status_label: 'Approved', status_text: 'Approved', flags: [], clip: s.clip || SHOTS[0].clip, image: s.image || FPIC1})),
  missing_references: []};

export const API = {
  '/explainer/shorts': [{id: 7, title: 'Sample: savers vs spenders', status: 'story', updated_at: '2026-12-12T20:00:00Z', created_at: '2026-12-12T19:00:00Z'}],
  '/episodes': [],
  '/from-video/projects': [PROJECT, NEW_PROJECT].map(({shots, references, last_paste, ...p}) => p),
  '/from-video/projects?archived=true': [{...PROJECT, id: 9, title: 'Sample: An old test list', archived: true, status: {tone: '', text: 'Archived'},
    counts: {shots: 2, approved: 0, images: 1, clips: 0}}],
  '/from-video/projects/1': PROJECT,
  '/from-video/projects/2': NEW_PROJECT,
  '/from-video/projects/1/shots/3': SHOT3,
  '/from-video/projects/1/shots/1': SHOT1,
  '/from-video/projects/1/shots/2': SHOT2,
  '/from-video/projects/1/frames': FRAMES,
  '/from-video/projects/1/assembly': ASSEMBLY,
  '/from-video/projects/4': PROJECT_READY,
  '/from-video/projects/4/assembly': ASSEMBLY_READY,
  '/from-video/projects/4/pastes?n=2': [{id: 1, at: '2026-12-12T18:05:00Z', chars: 974, sha256: '', added: [1, 2, 3], updated: [], unchanged: [], flags: 2},
    {id: 2, at: T, chars: 661, sha256: '', added: [4], updated: [2], unchanged: [], flags: 1}],
  '/from-video/projects/4/refs?archived=true': [],
  '/from-video/projects/1/reference': REFERENCE,
  '/from-video/projects/2/reference': EMPTY_REFERENCE,
  '/from-video/projects/1/reference/transcript/history': [{text: TRANSCRIPT, source: 'pasted', at: T},
    {text: 'KAY: Who moved my plant?\nROB: It looked thirsty.\n(Sample, first paste.)', source: 'pasted', at: '2026-12-12T18:00:00Z'}],
  '/from-video/projects/2/reference/transcript/history': [],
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
  // M4a
  '/from-video/projects/3': STEP1_PROJECT,
  '/from-video/projects/3/refs?archived=true': [],
  '/from-video/projects/3/texts': EMPTY_TEXTS,
  '/from-video/projects/3/pastes?n=1': [{id: 3, at: T, chars: 812, sha256: '', added: [], updated: [], unchanged: [], flags: 1}],
  '/from-video/library/items': ITEMS,
  '/from-video/library/items?kind=character': ITEMS.filter(i => i.kind === 'character'),
  '/from-video/library/items?kind=character&archived=true': [{...item(7, 'chr_77f0e2aa', 'character', 'Old Kay test', [ver(71, 1, 'draft')], []), archived: true}],
  '/from-video/library/items?kind=set': ITEMS.filter(i => i.kind === 'set'),
  '/from-video/library/items?kind=set&archived=true': [],
  ...Object.fromEntries(ITEMS.map(i => [`/from-video/library/items/${i.gid}`, {...i, all: [...ITEM_VERSIONS[i.id]].reverse()}])),
  '/from-video/library/acting-bible': BIBLE,
  '/from-video/projects/1/texts/acting_bible/history?v=3': [
    {id: 3, text: 'ACTING BIBLE v3 (sample text, this project\'s own copy before the Library)', source: 'typed', at: '2026-12-11T12:00:00Z'},
    {id: 2, text: 'ACTING BIBLE v2 (sample text)', source: 'typed', at: '2026-12-10T12:00:00Z'},
    {id: 1, text: 'ACTING BIBLE v1 (sample text)', source: 'typed', at: '2026-12-09T12:00:00Z'}],
};
