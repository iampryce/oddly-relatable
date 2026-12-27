import test from 'node:test';
import assert from 'node:assert';
import {clock, sending, tone} from './format.ts';

test('durations and status colours', () => {
  assert.equal(clock(75), '1:15');
  assert.equal(clock(null), '—');
  assert.equal(tone('failed'), 'bad');
  assert.equal(tone('permission_required'), 'warn');
  assert.equal(tone('permission'), 'good');
  assert.equal(tone('prohibited'), 'bad');
});

test('upload progress in plain words', () => {
  const MB = 1048576;
  assert.deepEqual(sending(0, 1024 * MB, 0), {percent: 0, text: '0 of 1,024 MB (0%)'});
  const half = sending(512 * MB, 1024 * MB, 64000);       // 8 MB a second, 64 seconds to go
  assert.equal(half.percent, 50);
  assert.equal(half.text, '512 of 1,024 MB (50%) · 8 MB/s · about 2 min left');
  assert.equal(sending(1000 * MB, 1024 * MB, 100000).text, '1,000 of 1,024 MB (97%) · 10 MB/s · a few seconds left');
  assert.equal(sending(1024 * MB, 1024 * MB, 120000).percent, 100);
  assert.equal(sending(1, 0, 0).percent, 0);
  assert.equal(sending(2.5 * MB, 5 * MB, 500).text, '2.5 of 5 MB (50%)');
});

import {kindName, took} from './format.ts';
test('task names and durations are plain words', () => {
  assert.equal(kindName('render'), 'Making the video');
  assert.equal(kindName('make_thing'), 'Make thing');
  assert.equal(took('2026-12-01T10:00:00', '2026-12-01T10:00:45'), '45 s');
  assert.equal(took('2026-12-01T10:00:00Z', '2026-12-01T10:03:20Z'), '3 min 20 s');
  assert.equal(took(null), '');
});
test('hours', () => { assert.equal(took('2026-12-01T10:00:00Z', '2026-12-01T12:05:00Z'), '2 h 5 min'); });

import {watchLink} from './format.ts';
test('every stored id gets a watch link except the by-hand marker', () => {
  assert.equal(watchLink('dQw4w9WgXcQ'), 'https://youtu.be/dQw4w9WgXcQ');
  assert.equal(watchLink('manual'), '');
  assert.equal(watchLink(''), '');
  assert.equal(watchLink(undefined), '');
});
