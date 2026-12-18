import test from 'node:test';
import assert from 'node:assert';
import {clock, tone} from './format.ts';

test('durations and status colours', () => {
  assert.equal(clock(75), '1:15');
  assert.equal(clock(null), '—');
  assert.equal(tone('failed'), 'bad');
  assert.equal(tone('permission_required'), 'warn');
  assert.equal(tone('permission'), 'good');
  assert.equal(tone('prohibited'), 'bad');
});
