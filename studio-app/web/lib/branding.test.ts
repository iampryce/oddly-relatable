import {test} from 'node:test';
import assert from 'node:assert/strict';
import {diff, forShape, getIn, merge, setIn, target} from './branding.ts';

const kit = {text: {subtitles: {size: 80, color: '#FFFFFF'}}, watermark: {enabled: false, x: 0.9}, identity: {font: 'sans'},
  formats: {'16:9': {text: {subtitles: {size: 50}}}, '9:16': {}, '1:1': {}}};

test('setIn changes a copy and leaves the original alone', () => {
  const next = setIn(kit, ['text', 'subtitles', 'size'], 90);
  assert.equal(getIn(next, ['text', 'subtitles', 'size']), 90);
  assert.equal(kit.text.subtitles.size, 80);
  assert.equal(getIn(next, ['watermark', 'x']), 0.9);
});

test('a shape sees the shared settings with its own changes laid over them', () => {
  assert.equal(getIn(forShape(kit, '16:9'), ['text', 'subtitles', 'size']), 50);
  assert.equal(getIn(forShape(kit, '16:9'), ['text', 'subtitles', 'color']), '#FFFFFF');
  assert.equal(getIn(forShape(kit, '9:16'), ['text', 'subtitles', 'size']), 80);
});

test('edits go to one shape for shaped parts, and always to the shared copy for colours and pictures', () => {
  assert.deepEqual(target('16:9', ['text', 'headline', 'size']), ['formats', '16:9', 'text', 'headline', 'size']);
  assert.deepEqual(target('16:9', ['identity', 'font']), ['identity', 'font']);
  assert.deepEqual(target('all', ['watermark', 'x']), ['watermark', 'x']);
});

test('a story override is only what changed', () => {
  const edited = setIn(setIn(kit, ['text', 'subtitles', 'size'], 60), ['watermark', 'enabled'], true);
  assert.deepEqual(diff(kit, edited), {text: {subtitles: {size: 60}}, watermark: {enabled: true}});
  assert.deepEqual(diff(kit, kit), {});
});

test('merge lays one object over another', () => {
  assert.deepEqual(merge({a: {b: 1, c: 2}}, {a: {c: 3}}), {a: {b: 1, c: 3}});
});
