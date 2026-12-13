// The screens to render. page/shell are source paths (/web = studio-app/web, /render = this folder).
const W = '/web/app/(studio)', SHELL = '/web/components/Shell.tsx', FV = `${W}/voiced/from-video`;
const fv = (name, label, page, path, params, height, width = 1280, search) => ({name, label, page, shell: SHELL, route: {path, params, search}, width, height});
export const PAGES = [
  fv('fv-home', 'Home (current, with From video)', `${W}/page.tsx`, '/', {}, 760),
  fv('fv-index', 'From video: all shot lists', `${FV}/page.tsx`, '/voiced/from-video', {}, 900),
  fv('fv-project', 'From video: a project with shots and flags', `${FV}/[id]/page.tsx`, '/voiced/from-video/1', {id: '1'}, 1500),
  fv('fv-project-paste', 'From video: after a paste, parts not used', `${FV}/[id]/page.tsx`, '/voiced/from-video/2', {id: '2'}, 1450),
  fv('fv-shot', 'From video: shot card', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', {id: '1', n: '3'}, 2100),
  fv('fv-refs', 'From video: references', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', {id: '1'}, 1400),
  fv('fv-archive', 'Archive', `${W}/archive/page.tsx`, '/archive', {}, 800),
  fv('fv-project-mobile', 'From video: project (phone)', `${FV}/[id]/page.tsx`, '/voiced/from-video/1', {id: '1'}, 2000, 390),
  fv('fv-shot-mobile', 'From video: shot card (phone)', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', {id: '1', n: '3'}, 3000, 390),
  fv('flow-home', 'Flow-style proposal: Home', '/render/flow/FlowHome.tsx', '/', {}, 820),
  fv('flow-project-shots', 'Flow-style proposal: project, Shot list', '/render/flow/FlowProject.tsx', '/voiced/from-video/1', {id: '1'}, 1050, 1440),
  fv('flow-characters', 'Flow-style proposal: Characters', '/render/flow/FlowCharacters.tsx', '/voiced/from-video/1', {id: '1'}, 1050, 1440),
  fv('flow-scenes', 'Flow-style proposal: Scenes', '/render/flow/FlowScenes.tsx', '/voiced/from-video/1', {id: '1'}, 1050, 1440),
  fv('flow-project-mobile', 'Flow-style proposal: project (phone)', '/render/flow/FlowProject.tsx', '/voiced/from-video/1', {id: '1'}, 1400, 390),
  // Milestone 1 (2026-12-13): the From video pages inside the project frame (real layout, real pages).
  ...[
    ['m1-project', 'Milestone 1: shot list in the project frame', `${FV}/[id]/page.tsx`, '/voiced/from-video/1', {id: '1'}, 1250, 1440],
    ['m1-project-paste', 'Milestone 1: first paste, parts not used (chat)', `${FV}/[id]/page.tsx`, '/voiced/from-video/2', {id: '2'}, 900, 1440],
    ['m1-shot', 'Milestone 1: shot card in the project frame', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', {id: '1', n: '3'}, 2100, 1440],
    ['m1-refs', 'Milestone 1: references in the project frame', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', {id: '1'}, 1350, 1440],
    ['m1-archived', 'Milestone 1: Archived (new page)', `${FV}/[id]/archived/page.tsx`, '/voiced/from-video/1/archived', {id: '1'}, 800, 1440],
    ['m1-project-mobile', 'Milestone 1: shot list (phone)', `${FV}/[id]/page.tsx`, '/voiced/from-video/1', {id: '1'}, 1900, 390],
    ['m1-project-paste-mobile', 'Milestone 1: first paste (phone)', `${FV}/[id]/page.tsx`, '/voiced/from-video/2', {id: '2'}, 1100, 390],
    ['m1-shot-mobile', 'Milestone 1: shot card (phone)', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', {id: '1', n: '3'}, 3100, 390],
  ].map(([name, label, page, path, params, height, width]) => ({...fv(name, label, page, path, params, height, width), layout: `${FV}/[id]/layout.tsx`})),
  // Milestone 2 (2026-12-13): the media views (All media, Images, Clips, Uploads) in the project frame.
  ...[
    ['m2-media', 'Milestone 2: All media', 'media', 1, 1150, 1440],
    ['m2-images', 'Milestone 2: Images', 'images', 1, 1150, 1440],
    ['m2-clips', 'Milestone 2: Clips', 'clips', 1, 900, 1440],
    ['m2-uploads', 'Milestone 2: Uploads', 'uploads', 1, 900, 1440],
    ['m2-empty', 'Milestone 2: All media, nothing added yet', 'media', 2, 700, 1440],
    ['m2-media-mobile', 'Milestone 2: All media (phone)', 'media', 1, 1500, 390],
    ['m2-uploads-mobile', 'Milestone 2: Uploads (phone)', 'uploads', 1, 1150, 390],
  ].map(([name, label, kind, id, height, width]) => ({...fv(name, label, `${FV}/[id]/${kind}/page.tsx`, `/voiced/from-video/${id}/${kind}`, {id: String(id)}, height, width),
    layout: `${FV}/[id]/layout.tsx`})),
  {...fv('m2-project', 'Milestone 2: shot list with the full menu', `${FV}/[id]/page.tsx`, '/voiced/from-video/1', {id: '1'}, 1250, 1440), layout: `${FV}/[id]/layout.tsx`},
  // Milestone 3 (2026-12-13): Characters (style lock, full-body picture, what identifies it, voice, lock) and the shot card.
  ...[
    ['m3-characters', 'Milestone 3: Characters', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', 1, 1900, 1440],
    ['m3-characters-empty', 'Milestone 3: Characters, none yet', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/2/refs', 2, 1000, 1440],
    ['m3-shot', 'Milestone 3: shot card with the locks', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', 1, 1100, 1440],
    ['m3-characters-mobile', 'Milestone 3: Characters (phone)', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', 1, 3400, 390],
  ].map(([name, label, page, path, id, height, width]) => ({...fv(name, label, page, path, {id: String(id), n: '3'}, height, width),
    layout: `${FV}/[id]/layout.tsx`})),
  // Follow-on to milestone 3 (2026-12-13): Style and rules, the shot card's Acting section (shown opened), Step 1 texts on Characters.
  ...[
    ['fo-rules', 'Follow-on: Style and rules', `${FV}/[id]/rules/page.tsx`, '/voiced/from-video/1/rules', 1, 2300, 1440],
    ['fo-rules-empty', 'Follow-on: Style and rules, nothing saved yet', `${FV}/[id]/rules/page.tsx`, '/voiced/from-video/2/rules', 2, 1900, 1440],
    ['fo-shot-acting', 'Follow-on: shot card, Acting opened', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', 1, 2700, 1440, true],
    ['fo-shot-closed', 'Follow-on: shot card, Acting closed (as it opens)', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', 1, 1300, 1440],
    ['fo-characters', 'Follow-on: Characters with the Step 1 texts', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', 1, 2200, 1440],
    ['fo-rules-mobile', 'Follow-on: Style and rules (phone)', `${FV}/[id]/rules/page.tsx`, '/voiced/from-video/1/rules', 1, 3600, 390],
    ['fo-shot-acting-mobile', 'Follow-on: shot card, Acting opened (phone)', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', 1, 4200, 390, true],
  ].map(([name, label, page, path, id, height, width, openActing]) => ({...fv(name, label, page, path, {id: String(id), n: '3'}, height, width),
    layout: `${FV}/[id]/layout.tsx`, openActing: !!openActing})),
  // M4a (2026-12-13): the shared Library (Characters, Sets, Acting bible), an item's versions, and the changed project pages.
  ...[
    ['m4a-library-characters', 'M4a: Library › Characters', `${W}/voiced/library/page.tsx`, '/voiced/library', {}, 1100, 1440],
    ['m4a-library-sets', 'M4a: Library › Sets', `${W}/voiced/library/sets/page.tsx`, '/voiced/library/sets', {}, 900, 1440],
    ['m4a-library-item', 'M4a: a character with a locked version and a draft', `${W}/voiced/library/item/[gid]/page.tsx`, '/voiced/library/item/chr_3f9a21c0', {gid: 'chr_3f9a21c0'}, 1900, 1440],
    ['m4a-acting-bible', 'M4a: Library › Acting bible', `${W}/voiced/library/acting-bible/page.tsx`, '/voiced/library/acting-bible', {}, 1500, 1440],
    ['m4a-library-characters-mobile', 'M4a: Library › Characters (phone)', `${W}/voiced/library/page.tsx`, '/voiced/library', {}, 1700, 390],
    ['m4a-library-item-mobile', 'M4a: a character\'s versions (phone)', `${W}/voiced/library/item/[gid]/page.tsx`, '/voiced/library/item/chr_3f9a21c0', {gid: 'chr_3f9a21c0'}, 2400, 390],
  ].map(([name, label, page, path, params, height, width]) => fv(name, label, page, path, params, height, width)),
  ...[
    ['m4a-characters', 'M4a: project Characters with library versions', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', 1, 2500, 1440],
    ['m4a-rules', 'M4a: Style and rules (pinned acting bible, locked prefixes)', `${FV}/[id]/rules/page.tsx`, '/voiced/from-video/1/rules', 1, 2700, 1440],
    ['m4a-shot-prefix', 'M4a: shot card with prefix warnings', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', 1, 1400, 1440],
    ['m4a-step1-library-match', 'M4a: chat after a Step 1 paste, a name already in the library', `${FV}/[id]/page.tsx`, '/voiced/from-video/3', 3, 900, 1440],
    ['m4a-characters-mobile', 'M4a: project Characters (phone)', `${FV}/[id]/refs/page.tsx`, '/voiced/from-video/1/refs', 1, 4200, 390],
    ['m4a-rules-mobile', 'M4a: Style and rules (phone)', `${FV}/[id]/rules/page.tsx`, '/voiced/from-video/1/rules', 1, 4200, 390],
    ['m4a-step1-library-match-mobile', 'M4a: Step 1 library question (phone)', `${FV}/[id]/page.tsx`, '/voiced/from-video/3', 3, 1300, 390],
  ].map(([name, label, page, path, id, height, width]) => ({...fv(name, label, page, path, {id: String(id), n: '3'}, height, width),
    layout: `${FV}/[id]/layout.tsx`})),
  // P1 and P2 (2026-12-13): the Providers panel (plain links) and the shot card's quick actions.
  ...[
    ['p1-providers-settings', 'P1: Settings, the Providers section', '/render/p1/SettingsProviders.tsx', '/settings', {}, 520, 1440],
    ['p1-providers-settings-mobile', 'P1: Settings, the Providers section (phone)', '/render/p1/SettingsProviders.tsx', '/settings', {}, 760, 390],
  ].map(([name, label, page, path, params, height, width]) => fv(name, label, page, path, params, height, width)),
  ...[
    ['p2-shot-card', 'P2: shot card, Copy prompt (video), Download references, Next shot', 1, 3, 1500, 1440],
    ['p2-shot-card-approved', 'P2: an approved shot: Next shot is the main button', 1, 1, 900, 1440],
    ['p2-shot-card-mobile', 'P2: shot card quick actions (phone)', 1, 3, 1500, 390],
    // M4b (2026-12-13): prompt versions, Made from, Approve and the production snapshot.
    ['m4b-shot-made-from', 'M4b: shot card, Made from (an older prompt), Approve waits for the clip', 1, 3, 2300, 1440],
    ['m4b-shot-approved', 'M4b: an approved shot with its read-only snapshots', 1, 1, 2700, 1440],
    ['m4b-shot-made-from-mobile', 'M4b: shot card, Made from (phone)', 1, 3, 3400, 390],
    ['m4b-shot-approved-mobile', 'M4b: an approved shot, snapshots (phone)', 1, 1, 4200, 390],
  ].map(([name, label, id, n, height, width]) => ({...fv(name, label, `${FV}/[id]/shot/[n]/page.tsx`, `/voiced/from-video/${id}/shot/${n}`,
    {id: String(id), n: String(n)}, height, width), layout: `${FV}/[id]/layout.tsx`})),
  // M4c (2026-12-13): the Reference page (test only, private).
  ...[
    ['m4c-reference', 'M4c: Reference: video, player, waveform, contact sheets, shot cuts, transcript', 1, 2700, 1440],
    ['m4c-reference-empty', 'M4c: Reference, nothing added yet', 2, 1300, 1440],
    ['m4c-reference-mobile', 'M4c: Reference (phone)', 1, 4300, 390],
  ].map(([name, label, id, height, width]) => ({...fv(name, label, `${FV}/[id]/reference/page.tsx`, `/voiced/from-video/${id}/reference`,
    {id: String(id)}, height, width), layout: `${FV}/[id]/layout.tsx`})),
  // M4d (2026-12-13): Frames (named master pictures) and the shot card's Start frame.
  ...[
    ['m4d-frames', 'M4d: Frames: an approved frame two shots share, a draft, one waiting for its picture', `${FV}/[id]/frames/page.tsx`, '/voiced/from-video/1/frames', 1, 2600, 1440],
    ['m4d-frames-mobile', 'M4d: Frames (phone)', `${FV}/[id]/frames/page.tsx`, '/voiced/from-video/1/frames', 1, 3900, 390],
    ['m4d-shot-shared-frame', "M4d: shot card on a shared, approved frame (the frame's prompt, Approve ready)", `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/2', 1, 2500, 1440],
    ['m4d-shot-draft-frame', 'M4d: shot card on a draft frame (Approve this frame)', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/3', 1, 2500, 1440],
    ['m4d-shot-shared-frame-mobile', 'M4d: shot card on a shared frame (phone)', `${FV}/[id]/shot/[n]/page.tsx`, '/voiced/from-video/1/shot/2', 1, 3900, 390],
    // M10a (2026-12-13): Build full video on the Shot list page, with the voice track.
    ['m10a-build-missing', 'M10a: Build full video says what is missing', `${FV}/[id]/page.tsx`, '/voiced/from-video/1', 1, 1700, 1440],
    ['m10a-build-ready', 'M10a: Build full video · Free, two builds (newest first), the voice track', `${FV}/[id]/page.tsx`, '/voiced/from-video/4', 4, 2000, 1440],
    ['m10a-build-ready-mobile', 'M10a: Build full video (phone)', `${FV}/[id]/page.tsx`, '/voiced/from-video/4', 4, 3000, 390],
  ].map(([name, label, page, path, id, height, width]) => ({...fv(name, label, page, path, {id: String(id), n: path.split('/').pop()}, height, width),
    layout: `${FV}/[id]/layout.tsx`})),
];
