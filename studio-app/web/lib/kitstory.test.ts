import {test} from 'node:test';
import assert from 'node:assert/strict';
import {characterLine, checkStatus, customSlug, missingChoiceLabel, renderBusy, renderButton, renderStatus} from './kitstory.ts';
import type {KitCheck, KitRender} from './kitstory.ts';

const ok: KitCheck = {ok: true, story: {}, notes: [], flags: [], set: 'bedroom', seconds: 14.8, fix_prompt: null};
const bad: KitCheck = {ok: false, story: {}, notes: [], flags: [{where: 'beats[2]', message: "pose 'moonwalk' does not exist"}], fix_prompt: 'x'};

test('the character line shows the name and how many poses it can act', () => {
  assert.equal(characterLine({id: 1, name: 'Mia', poses: ['stand', 'sit'], identity: 'bun'}), 'Mia · 2 poses');
  assert.equal(characterLine({id: 1, name: 'Mia', poses: Array(16).fill('p'), pose_count: 18, identity: 'bun'}), 'Mia · 18 poses, 16 actions');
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

test('a plain-words action offers the closest pose for free or a new pose with a price; new characters ask for a sheet first', () => {
  const m = {beat: 2, who: 'Mia', word: 'pours a coffee', closest: 'stand'};
  assert.equal(missingChoiceLabel(m, 'closest'), 'Use the "stand" pose (free)');
  assert.match(missingChoiceLabel(m, 'new'), /\$0\.04.*confirm/);
  assert.equal(customSlug('pours a coffee!'), 'x_pours_a_coffee');
  assert.match(checkStatus({...bad, missing_poses: [m]}), /1 action need a pose/);
  assert.match(checkStatus({...bad, new_characters: [{name: 'Bo', look: 'tall'}]}), /new character needs a pose sheet/i);
});
