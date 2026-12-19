import {test} from 'node:test';
import assert from 'node:assert/strict';
import {dateText, DEFAULT_SEARCH, describe, inView, popularityText} from './recency.ts';

test('the default search is the last 10 years by popularity', () => {
  assert.deepEqual(DEFAULT_SEARCH, {period: '10y', ranking: 'popularity'});
  assert.match(describe(DEFAULT_SEARCH), /last 10 years, ranked by popularity/);
  assert.match(describe({period: 'any', ranking: 'relevance'}), /any time, ranked by best match/);
});

test('older results are put away unless already chosen', () => {
  const old = {id: 1, status: 'found', in_period: false};
  assert.equal(inView(old), false);
  assert.equal(inView(old, [1]), true);
  assert.equal(inView({...old, status: 'approved'}), true);
  assert.equal(inView({id: 2, status: 'found', in_period: true}), true);
});

test('unknown dates and numbers are said to be unknown, never zero', () => {
  assert.equal(dateText({}), 'Publication date not stated');
  assert.equal(popularityText({}), 'Popularity not reported');
  assert.equal(popularityText({views: 1250000, likes: 0}), '1.3M views · 0 likes');
  assert.equal(dateText({published_at: '2025-04-19T20:52:49Z', original_date: '1950-01-19T00:00:00Z'}),
    'Published 19 Apr 2025 · source dates the work 1950');
});
