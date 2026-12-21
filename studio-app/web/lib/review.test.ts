import test from 'node:test';
import assert from 'node:assert/strict';
import {around, counts, fault, FRAME, length, move, timecode, view} from './review.ts';

const cut = {start: 100, end: 130};

test('each point moves on its own and stays inside the film', () => {
  assert.deepEqual(move(cut, 'start', 95.5, 6000), {start: 95.5, end: 130});
  assert.deepEqual(move(cut, 'end', 140, 6000), {start: 100, end: 140});
  assert.deepEqual(move(cut, 'start', -4, 6000), {start: 0, end: 130});
  assert.deepEqual(move(cut, 'end', 9000, 6000), {start: 100, end: 6000});
  assert.deepEqual(move(cut, 'start', 500, 6000), {start: 129.967, end: 130});
  assert.deepEqual(move(cut, 'end', 1, 6000), {start: 100, end: 100.033});
  assert.deepEqual(move(cut, 'start', NaN, 6000), cut);
});

test('a frame step and the length follow at once', () => {
  assert.equal(move(cut, 'start', cut.start + FRAME, 6000).start, 100.033);
  assert.equal(length(move(cut, 'end', 131.5, 6000)), 31.5);
  assert.equal(fault(cut), '');
  assert.match(fault({start: 0, end: 4}), /short/);
  assert.match(fault({start: 0, end: 91}), /long/);
});

test('context around the passage and each cut point stays inside the film', () => {
  assert.deepEqual(view(cut, {start: 90, end: 130}, 6000, 30), {start: 60, end: 160});
  assert.deepEqual(view({start: 5, end: 20}, {start: 5, end: 20}, 25, 30), {start: 0, end: 25});
  assert.deepEqual(around(1, 6000), {start: 0, end: 4});
  assert.deepEqual(around(130, 131), {start: 127, end: 131});
});

test('timecodes show tenths, and moments are counted by state', () => {
  assert.equal(timecode(1940.19), '32:20.2');
  assert.equal(timecode(3725), '1:02:05.0');
  assert.equal(timecode(59.96), '1:00.0');
  assert.deepEqual(counts([{status: 'new'}, {status: 'kept'}, {status: 'kept'}]), {new: 1, reviewing: 0, kept: 2, rejected: 0});
});
