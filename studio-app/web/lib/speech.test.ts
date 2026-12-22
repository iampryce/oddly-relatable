import {test} from 'node:test';
import assert from 'node:assert/strict';
import {cueAt, wordAt, type Cue, type Word} from './speech.ts';

const w = (id: string, start: number, end: number): Word => ({id, text: id, start, end, confidence: 0.9});
const words = [w('a', 1, 1.5), w('b', 1.5, 2), w('c', 3, 3.4)];
const cues: Cue[] = [{id: 'c1', start: 1, end: 2.5, words: ['a', 'b'], text: 'a b', unaligned: false}];

test('finds the word being said, and none in a gap', () => {
  assert.equal(wordAt(words, 1.2)?.id, 'a');
  assert.equal(wordAt(words, 1.5)?.id, 'b');
  assert.equal(wordAt(words, 2.5), null);
});

test('finds the cue on screen', () => {
  assert.equal(cueAt(cues, 2.4)?.id, 'c1');
  assert.equal(cueAt(cues, 2.5), null);
});
