import {test} from 'node:test';
import assert from 'node:assert/strict';
import {problem, request, silence, span} from './clips.ts';

const lines = [{start: 0, end: 3, text: 'a'}, {start: 3.2, end: 12, text: 'b'}, {start: 12, end: 130, text: 'c'}];

test('a passage runs between the two sentences tapped, in either order', () => {
  assert.deepEqual(span(1, 0), [0, 1]);
  assert.deepEqual(request(lines, [{from: 0, to: 1, title: ' Hi ', headline: ''}]), [{start: 0, end: 12, title: 'Hi', headline: ''}]);
});

test('clips that are too short or too long are explained before anything is made', () => {
  assert.match(problem(lines, {from: 0, to: 0}), /too short/);
  assert.match(problem(lines, {from: 2, to: 2}), /too long/);
  assert.equal(problem(lines, {from: 0, to: 1}), '');
});

test('a long gap with no talking is pointed out', () => {
  assert.equal(silence([{start: 0, end: 1, text: 'a'}, {start: 29, end: 34, text: 'b'}], {from: 0, to: 1}), 28);
  assert.equal(silence(lines, {from: 1, to: 1}), 0);
});
