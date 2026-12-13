import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {PROVIDERS, PROVIDERS_NOTE, providerLinkProps} from './providers.ts';

test('the three providers and their addresses, nothing added to an address', () => {
  assert.deepEqual(PROVIDERS.map(p => [p.name, p.href]),
    [['ChatGPT', 'https://chatgpt.com/'], ['Google Flow', 'https://labs.google/fx/tools/flow'], ['Grok', 'https://grok.com/']]);
  for (const p of PROVIDERS) {
    const u = new URL(p.href);
    assert.equal(u.protocol, 'https:');
    assert.equal(u.search, '', `${p.name}: no query string`);
    assert.equal(u.hash, '', `${p.name}: no fragment`);
    assert.doesNotMatch(p.href, /[{}$<>]/, `${p.name}: no placeholder`);
  }
});

test('every Open button is a plain link to a new tab that hides the studio page', () => {
  for (const p of PROVIDERS) {
    const a = providerLinkProps(p);
    assert.deepEqual(Object.keys(a).sort(), ['href', 'rel', 'target']);    // no onClick or anything else
    assert.equal(a.href, p.href);
    assert.equal(a.target, '_blank');
    assert.match(a.rel, /\bnoopener\b/);
    assert.match(a.rel, /\bnoreferrer\b/);
  }
  assert.match(PROVIDERS_NOTE, /stores nothing and sends nothing/);
});

test('the Providers component renders links only: no button, form, click handler, request or storage', () => {
  const src = readFileSync(new URL('../components/Providers.tsx', import.meta.url), 'utf8');
  const code = src.split('\n').filter(l => !l.trim().startsWith('//')).join('\n');
  assert.match(code, /<a key=\{p\.id\}[^>]*\{\.\.\.providerLinkProps\(p\)\}/);
  for (const bad of ['<button', '<form', 'onClick', 'fetch(', 'api(', 'useApi', 'useAction', 'window.open', 'localStorage',
    'sessionStorage', 'document.cookie', 'href="http']) {
    assert.ok(!code.includes(bad), `Providers.tsx must not contain ${bad}`);
  }
});
