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
];
