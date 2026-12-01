import {test} from 'node:test';
import assert from 'node:assert/strict';
import {detectInput, parseKitStory, titleFor} from './intake.ts';

test('a short sentence is an idea', () => {
  assert.equal(detectInput('people who save vs people who spend'), 'idea');
  assert.equal(detectInput('Why do we yawn when others yawn?'), 'idea');
  assert.equal(detectInput(''), 'idea');
});

test('prose with several sentences, lines or many words is a rough story', () => {
  assert.equal(detectInput('Mia sets seven alarms. Each one she snoozes with a bigger sigh. In the end she wakes up before the first alarm.'), 'concept');
  assert.equal(detectInput('Scene 1: alarm rings\nScene 2: she snoozes\nScene 3: she is late'), 'concept');
  assert.equal(detectInput(Array(60).fill('word').join(' ')), 'concept');
});

test('JSON in the posekit schema is a finished story, even inside a code fence or with a sentence around it', () => {
  const story = {schema: 'posekit-1', title: 'Snooze', beats: [{character: 'Mia', pose: 'sit', emotion: 'calm', seconds: 2}]};
  assert.equal(detectInput(JSON.stringify(story)), 'story');
  assert.equal(detectInput('```json\n' + JSON.stringify(story, null, 1) + '\n```'), 'story');
  assert.equal(detectInput('Here is the story: ' + JSON.stringify(story) + ' enjoy'), 'story');
  assert.equal(detectInput(JSON.stringify({beats: [{pose: 'wave'}]})), 'story');            // no schema word, but beats name poses
  assert.equal(parseKitStory('{"a": 1}'), null);
  assert.equal(detectInput('{"some": "other json", "beats": []}'), 'idea');
});

test('a story gets its own title, anything else is kept verbatim', () => {
  assert.equal(titleFor(JSON.stringify({schema: 'posekit-1', title: 'Snooze', beats: []}), 'story'), 'Snooze');
  assert.equal(titleFor('  my concept text  ', 'concept'), 'my concept text');
});
