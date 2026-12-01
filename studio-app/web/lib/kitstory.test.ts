import {test} from 'node:test';
import assert from 'node:assert/strict';
import {characterLine, checkStatus, renderBusy, renderButton, renderStatus} from './kitstory.ts';
import type {KitCheck, KitRender} from './kitstory.ts';

const ok: KitCheck = {ok: true, story: {}, notes: [], flags: [], set: 'bedroom', seconds: 14.8, fix_prompt: null};
const bad: KitCheck = {ok: false, story: {}, notes: [], flags: [{where: 'beats[2]', message: "pose 'moonwalk' does not exist"}], fix_prompt: 'x'};

test('the character line shows the name and how many poses it can act', () => {
  assert.equal(characterLine({id: 1, name: 'Mia', poses: ['stand', 'sit'], identity: 'bun'}), 'Mia · 2 poses');
});

test('one plain status for every state of the check', () => {
  assert.match(checkStatus(null), /Paste ChatGPT/);
  assert.equal(checkStatus(ok), 'Ready: 14.8 s in the bedroom set.');
  assert.match(checkStatus({...ok, notes: ['beat 2: pose typing was changed to type']}), /1 small change was made for you/);
  assert.match(checkStatus(bad), /1 thing to fix.*fix-it prompt/);
});

test('the render button is free and waits for a passing check', () => {
  assert.equal(renderButton(null, null).disabled, true);
  assert.equal(renderButton(bad, null).disabled, true);
  assert.deepEqual(renderButton(ok, null), {label: 'Render the preview · $0', disabled: false});
  const run: KitRender = {job: 1, status: 'running', progress: {frames_done: 120, frames: 360}, error: '', url: null};
  assert.equal(renderButton(ok, run).disabled, true);
  assert.equal(renderBusy(run), true);
  assert.equal(renderStatus(run), 'Drawing the video: 33%');
  assert.match(renderStatus({...run, status: 'succeeded', seconds: 15}), /Done: 15\.0 s/);
  assert.match(renderStatus({...run, status: 'failed', error: 'approve Mia first'}), /approve Mia first/);
});
