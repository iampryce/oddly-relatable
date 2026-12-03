import {test} from 'node:test';
import assert from 'node:assert/strict';
import {type KitRender, beatLines, progressOf, statusOf} from './kit.ts';

const r = (over: Partial<KitRender>): KitRender => ({id: 1, version: 1, kind: 'preview', format: 'landscape', status: 'done', step: '', error: '',
  build_seconds: 55, url: '/m', created_at: '', ...over});

test('the page shows one plain status and one button for the newest preview of the format', () => {
  assert.equal(statusOf([], 1, 'landscape').button, 'Make preview');
  assert.equal(statusOf([r({status: 'running'})], 1, 'landscape').tone, 'busy');
  assert.equal(statusOf([r({status: 'failed'}), r({})], 1, 'landscape').button, 'Try again');
  assert.equal(statusOf([r({})], 1, 'landscape').text, 'Preview ready: watch it');
  assert.equal(statusOf([r({format: 'shorts'})], 1, 'landscape').button, 'Make preview');   // another format is not this one
  assert.equal(statusOf([r({version: 1})], 2, 'landscape').button, 'Make preview');         // nor is an older version
});

test('build steps become plain words that only move forward', () => {
  const steps = ['', 'director: perf', 'drawing both panels (landscape_preview, 8 pieces, 4 at a time)', 'stacking the panels', 'typing the message', 'channel card', 'finished video.mp4 in 55 s'];
  const done = steps.map(step => progressOf({status: 'running', step}).done);
  assert.deepEqual([...done].sort((a, b) => a - b), done);
  assert.equal(progressOf({status: 'queued', step: ''}).done, 0);
});

test('each beat lists what each panel does, with repeats counted', () => {
  const story = {panels: [{id: 'top', label: 'A'}, {id: 'bottom', label: 'B'}], beats: [
    {seconds: 11, steps: {top: [{action: 'pick_up'}, {action: 'place'}, {action: 'pick_up'}]}}, {seconds: 6, steps: {}}]};
  const lines = beatLines(story);
  assert.deepEqual([lines[0].panels[0].does, lines[0].panels[1].does, lines[1].from, lines[1].to], ['pick up ×2, place', 'stands', 11, 17]);
});
