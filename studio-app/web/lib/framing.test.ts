import {test} from 'node:test';
import assert from 'node:assert/strict';
import {centreAt, isHeld, warning, type Shot} from './framing.ts';

const shot = (keys: [number, number][], over: Partial<Shot> = {}): Shot => ({start: keys[0][0], end: keys[keys.length - 1][0], keys, manual: false, faces: 1, fit: 1, clipped: 0, action: false, note: '', ...over});

test('the crop centre runs between points', () => {
  const s = shot([[0, 0.2], [2, 0.6]]);
  assert.equal(centreAt(s, -1), 0.2);
  assert.ok(Math.abs(centreAt(s, 1) - 0.4) < 1e-9);
  assert.equal(centreAt(s, 5), 0.6);
});

test('a shot with one position is held', () => {
  assert.equal(isHeld(shot([[0, 0.5], [3, 0.5]])), true);
  assert.equal(isHeld(shot([[0, 0.3], [3, 0.6]])), false);
});

test('warns only when faces do not fit', () => {
  assert.equal(warning(shot([[0, 0.5], [1, 0.5]])), '');
  assert.match(warning(shot([[0, 0.5], [1, 0.5]], {fit: 0.4})), /40%/);
  assert.match(warning(shot([[0, 0.5], [1, 0.5]], {clipped: 3})), /cut/);
});
