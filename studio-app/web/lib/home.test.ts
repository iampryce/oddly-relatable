import {test} from 'node:test';
import assert from 'node:assert/strict';
import {episodeStatus, explainerStatus, itemFromEpisode, itemFromShort, RECENT, recentItems} from './home.ts';

const NOW = Date.parse('2026-12-01T12:00:00Z');
const hoursAgo = (h: number) => new Date(NOW - h * 3600000).toISOString();

test('every Explainer status is one plain sentence, with no internal words', () => {
  assert.equal(explainerStatus('idea').text, 'Waiting for you: paste the story from ChatGPT');
  assert.equal(explainerStatus('rendering').tone, 'busy');
  assert.equal(explainerStatus('exported').text, 'Ready to post');
  for (const s of ['idea', 'story', 'rendering', 'rendered', 'approved', 'exported']) assert.doesNotMatch(explainerStatus(s).text, /code_vector|job|migrat|legacy/i);
});

test('episode statuses say what waits, what is running, what failed and what is posted', () => {
  assert.equal(episodeStatus('published', '').text, 'Posted');
  assert.equal(episodeStatus('production_failed', 'Fix the failed jobs and retry them').tone, 'bad');
  assert.equal(episodeStatus('producing', 'Production is running').tone, 'busy');
  assert.equal(episodeStatus('audio_labelling', 'x').text, 'Waiting for you: label the speakers');
  assert.equal(episodeStatus('odd_stage', 'Do the thing').text, 'Waiting for you: Do the thing');
  assert.equal(episodeStatus('final_approved', '').text, 'Ready to post');
});

test('narrated shorts and never-started items are hidden from Home, never labelled legacy', () => {
  const narrated = itemFromEpisode({id: 1, title: 'New short', stage: 'script_pending', kind: 'narrated_short', created_at: hoursAgo(1)}, NOW);
  assert.equal(narrated.hidden, true);
  assert.doesNotMatch(JSON.stringify(narrated), /legacy/i);
  assert.equal(itemFromEpisode({id: 3, title: 'Empty', stage: 'audio_upload', created_at: hoursAgo(30)}, NOW).hidden, true);
  assert.equal(itemFromEpisode({id: 4, title: 'Fresh', stage: 'audio_upload', created_at: hoursAgo(2)}, NOW).hidden, false);
  assert.equal(itemFromShort({id: 5, idea: 'savers', status: 'idea', created_at: hoursAgo(30)}, NOW).hidden, true);
  assert.equal(itemFromShort({id: 7, idea: 'x', status: 'exported', created_at: hoursAgo(300)}, NOW).hidden, false);
});

test('Home shows at most the six newest visible items, newest first', () => {
  const items = [];
  for (let i = 0; i < 9; i++) items.push(itemFromShort({id: i, idea: `idea ${i}`, status: 'story', updated_at: hoursAgo(10 - i), created_at: hoursAgo(10 - i)}, NOW));
  items.push(itemFromEpisode({id: 100, title: 'Old', stage: 'x', kind: 'narrated_short', updated_at: hoursAgo(1)}, NOW));
  const r = recentItems(items);
  assert.equal(r.length, RECENT);
  assert.deepEqual(r.map(i => i.id), [8, 7, 6, 5, 4, 3]);
});
