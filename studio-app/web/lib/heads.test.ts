import {test} from 'node:test';
import assert from 'node:assert/strict';
import {fmtUsd, headsButton, headsConfirmText, headsErrorText, headsStatus, type HeadsView} from './heads.ts';

const E = ['calm', 'happy', 'sad', 'angry', 'surprised', 'tired', 'unsure', 'proud'];
const view = (over: Partial<HeadsView> = {}): HeadsView => ({
  character: 1, name: 'Tess', expressions: E, have: [], ready: false, price_usd: 0.315,
  per_image: E.map((e, i) => ({expression: e, refs: i ? 2 : 1, usd: i ? 0.0396 : 0.0378})), spent_usd: 0, cap_usd: 1, over_cap: false,
  model: 'google/nano-banana-2.1/edit', job: null, images: {}, ...over});

test('the status is one plain sentence for every state', () => {
  assert.match(headsStatus(view()), /No faces yet/);
  assert.equal(headsStatus(view({have: E.slice(0, 3)})), '3 of 8 faces made');
  assert.equal(headsStatus(view({ready: true, have: E})), 'All 8 faces are ready');
  assert.equal(headsStatus(view({job: {id: 5, status: 'running', progress: {done: 2, total: 8}, error: ''}})), 'Making faces: 2 of 8 done…');
  assert.match(headsStatus(view({job: {id: 5, status: 'failed', progress: {}, error: 'x'}})), /went wrong/);
});

test('the button shows the price, and is off when running, done or over the limit', () => {
  assert.equal(headsButton(view()).label, 'Make the 8 faces · $0.32');
  assert.equal(headsButton(view()).disabled, false);
  assert.equal(headsButton(view({per_image: view().per_image.slice(0, 3), price_usd: 0.1})).label, 'Make the 3 missing faces · $0.10');
  assert.equal(headsButton(view({ready: true})).disabled, true);
  assert.equal(headsButton(view({job: {id: 1, status: 'queued', progress: {}, error: ''}})).disabled, true);
  const over = headsButton(view({over_cap: true, spent_usd: 0.8}));
  assert.equal(over.disabled, true);
  assert.match(over.why, /\$1\.00 limit for one character \(\$0\.80 already spent\)/);
});

test('the confirm text names the money and the limit; errors say what to do', () => {
  assert.equal(headsConfirmText(view({spent_usd: 0.315})), 'This will spend $0.32 (8 images). So far this character has used $0.32 of its $1.00 limit.');
  assert.equal(fmtUsd(0.0378), '$0.04');
  assert.match(headsErrorText('WaveSpeed: save the WaveSpeed API key under Settings'), /Add the WaveSpeed key in Settings/);
  assert.match(headsErrorText('this would pass the $1.00 cap for one character'), /Nothing was spent/);
  assert.match(headsErrorText('HTTP 500'), /press the button again/);
});
