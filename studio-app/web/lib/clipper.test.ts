import test from 'node:test';
import assert from 'node:assert/strict';
import {inBand, problem, stamp, type Moment} from './clipper.ts';

const m = (start: number, end: number, kind = 'talk') => ({id: `${start}`, start, end, kind}) as Moment;

test('moments are filtered by length and kind', () => {
  const list = [m(0, 20), m(30, 70, 'funny'), m(100, 180)];
  assert.deepEqual(inBand(list, 15, 30, '').map(x => x.start), [0]);
  assert.deepEqual(inBand(list, 0, 90, 'funny').map(x => x.start), [30]);
  assert.equal(inBand(list, 0, 90, '').length, 3);
});

test('a chosen window must fit the video and the limits', () => {
  assert.equal(problem(1, 31, 100), '');
  assert.match(problem(1, 3, 100), /short/);
  assert.match(problem(0, 95, 200), /long/);
  assert.match(problem(90, 120, 100), /inside/);
  assert.match(problem(NaN, 10, 100), /inside/);
});

test('times read like a player shows them', () => {
  assert.equal(stamp(65.9), '1:05');
  assert.equal(stamp(3725), '1:02:05');
});
