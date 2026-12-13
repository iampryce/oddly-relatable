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
];
