import test from 'node:test';
import assert from 'node:assert';
import {partsOf, pool} from './parts.ts';

test('a file is cut into parts that join up exactly', () => {
  const MB = 1048576;
  assert.deepEqual(partsOf(40 * MB, 16 * MB), [{start: 0, end: 16 * MB}, {start: 16 * MB, end: 32 * MB}, {start: 32 * MB, end: 40 * MB}]);
  assert.deepEqual(partsOf(16 * MB, 16 * MB), [{start: 0, end: 16 * MB}]);
  assert.deepEqual(partsOf(1, 16 * MB), [{start: 0, end: 1}]);
  assert.deepEqual(partsOf(0, 16 * MB), []);
  const odd = partsOf(1000003, 4096);
  assert.equal(odd[0].start, 0);
  assert.equal(odd.at(-1)!.end, 1000003);
  assert.ok(odd.every((p, i) => i === 0 || p.start === odd[i - 1].end));
});

test('parts are sent a few at a time, all of them', async () => {
  let running = 0, most = 0;
  const done: number[] = [];
  await pool(10, 4, async i => {
    running++; most = Math.max(most, running);
    await new Promise(r => setTimeout(r, 5));
    running--; done.push(i);
  });
  assert.deepEqual(done.sort((a, b) => a - b), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
  assert.equal(most, 4);
});

test('the first failure stops new parts starting and is the one reported', async () => {
  const started: number[] = [];
  await assert.rejects(pool(20, 2, async i => {
    started.push(i);
    await new Promise(r => setTimeout(r, 2));
    if (i === 3) throw new Error('part 3 failed');
  }), /part 3 failed/);
  assert.ok(started.length < 20);
  await pool(0, 4, async () => { throw new Error('never'); });
});
