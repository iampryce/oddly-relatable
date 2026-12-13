// Static mockup renderer (offline; no Next.js build needed). Run inside node:22 with --network none:
//   /web    = studio-app/web (read-only)      /render = this folder (read-only)
//   /work   = a scratch folder (writable)     /work/node_modules = studio-app/web node_modules (read-only)
// 1. transpiles the real pages and components (TypeScript, react-jsx) into /work/out, with next/link, next/navigation and
//    @/lib/hooks swapped for the stubs in ./stubs (useApi answers from fixtures.mjs: SAMPLE DATA),
// 2. renders each page in pages.mjs with react-dom/server and writes /work/html/<name>.html with globals.css inlined and a
//    "SAMPLE DATA" banner on top. shoot.sh then screenshots them with headless Chrome.
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import ts from '/work/node_modules/typescript/lib/typescript.js';
const req = createRequire('/work/out/x.js');

const OUT = '/work/out';
const STUB = {'next/link': 'link.js', 'next/navigation': 'navigation.js', '@/lib/hooks': 'hooks.js'};
const done = new Map();

function findSource(base) {
  for (const ext of ['', '.tsx', '.ts', '/index.tsx', '/index.ts']) if (fs.existsSync(base + ext) && fs.statSync(base + ext).isFile()) return base + ext;
  throw new Error('not found: ' + base);
}
function outPathFor(src) {
  const rel = src.startsWith('/web/') ? 'web/' + src.slice(5) : 'render/' + src.slice(8);
  return path.join(OUT, rel.replace(/\.(tsx|ts)$/, '.js'));
}
function resolveSpec(spec, from) {
  if (STUB[spec]) return path.join(OUT, 'stubs', STUB[spec]);
  if (spec.endsWith('.css')) return null;
  if (spec.startsWith('@/')) return transpile(findSource('/web/' + spec.slice(2)));
  if (spec.startsWith('.')) return transpile(findSource(path.resolve(path.dirname(from), spec)));
  return spec; // react, react-dom: from /work/node_modules
}
export function transpile(src) {
  if (done.has(src)) return done.get(src);
  const out = outPathFor(src);
  done.set(src, out);
  const code = ts.transpileModule(fs.readFileSync(src, 'utf8'), {fileName: src, compilerOptions: {
    module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true}}).outputText;
  const fixed = code.replace(/(import\s[^'"]*?from\s*|import\s*|export\s[^'"]*?from\s*)(['"])([^'"]+)\2;?/g, (m, head, q, spec) => {
    const r = resolveSpec(spec, src);
    return r === null ? '' : `${head}${q}${r}${q};`;
  });
  fs.mkdirSync(path.dirname(out), {recursive: true});
  fs.writeFileSync(out, fixed);
  return out;
}

fs.rmSync(OUT, {recursive: true, force: true});
fs.mkdirSync(path.join(OUT, 'stubs'), {recursive: true});
for (const f of fs.readdirSync('/render/stubs')) fs.copyFileSync(path.join('/render/stubs', f), path.join(OUT, 'stubs', f));
fs.copyFileSync('/render/fixtures.mjs', path.join(OUT, 'fixtures.mjs'));

const {createElement: h} = await import(req.resolve('react'));
const {renderToStaticMarkup} = await import(req.resolve('react-dom/server'));
const {PAGES} = await import('/render/pages.mjs');
const {API} = await import(path.join(OUT, 'fixtures.mjs'));
const css = fs.readFileSync('/web/app/globals.css', 'utf8') + '\n' + fs.readFileSync('/render/mockup.css', 'utf8');
const only = process.argv[2] ? new Set(process.argv[2].split(',')) : null;
fs.mkdirSync('/work/html', {recursive: true});
const sizes = [];
for (const p of PAGES) {
  if (only && !only.has(p.name)) continue;
  globalThis.__route = p.route; globalThis.__API = API; globalThis.__missing = new Set();
  const Page = (await import(transpile(p.page))).default;
  const Shell = p.shell ? (await import(transpile(p.shell))).default : null;
  const Layout = p.layout ? (await import(transpile(p.layout))).default : null;
  const inner = Layout ? h(Layout, null, h(Page)) : h(Page);
  let body = renderToStaticMarkup(Shell ? h(Shell, null, inner) : inner);
  if (globalThis.__missing.size) console.log(`${p.name}: no sample data for ${[...globalThis.__missing].join(', ')}`);
  const banner = `<div class="mockup-banner" role="note">SAMPLE DATA · mockup for review, not the live app · ${p.label}</div>`;
  // a static page cannot be clicked: openActing shows the shot card's collapsed Acting section opened
  if (p.openActing) body = body.replace('<details class="acting"', '<details open="" class="acting"');
  fs.writeFileSync(`/work/html/${p.name}.html`, `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${p.label} (sample data)</title><style>${css}</style></head><body>${banner}${body}</body></html>`);
  sizes.push(`${p.name} ${p.width} ${p.height}`);
  console.log('rendered', p.name);
}
fs.writeFileSync('/work/html/sizes.txt', sizes.join('\n') + '\n');
