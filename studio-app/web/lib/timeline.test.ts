import test from 'node:test';
import assert from 'node:assert';
import {add, move, positions, remove, split, trim, type Clip} from './timeline.ts';

const clip = (id: string, from: number, to: number, scene: number | null = null): Clip => ({id, asset_id: 1, in: from, out: to, scene});

test('trim stays inside the file and never empties a clip', () => {
  const clips = [clip('a', 1, 3)];
  assert.equal(trim(clips, 'a', 'out', 99, 5)[0].out, 5);
  assert.equal(trim(clips, 'a', 'in', -4)[0].in, 0);
  assert.equal(trim(clips, 'a', 'in', 9)[0].in, 2.8);
  assert.equal(trim(clips, 'a', 'out', 0)[0].out, 1.2);
});

test('split, move and add keep the originals and give new ids', () => {
  const clips = split([clip('a', 0, 4, 0)], 'a', 1.5);
  assert.deepEqual(clips.map(c => [c.in, c.out, c.scene]), [[0, 1.5, 0], [1.5, 4, 0]]);
  assert.equal(new Set(clips.map(c => c.id)).size, 2);
  assert.equal(split(clips, 'a', 0.1), clips);                       // too close to the start to cut
  assert.deepEqual(move(clips, clips[1].id, 0).map(c => c.in), [1.5, 0]);
  assert.equal(add(clips, {id: 7, duration: 2}).at(-1)!.out, 2);
  assert.equal(positions(clips).total, 4);
});

test('deleting the last clip of a scene leaves its line out, not otherwise', () => {
  const doc = {clips: [clip('a', 0, 1, 0), clip('b', 1, 2, 0), clip('c', 0, 1, 1)], muted: []};
  assert.deepEqual(remove(doc, 'a').muted, []);
  assert.deepEqual(remove(doc, 'c').muted, [1]);
});
