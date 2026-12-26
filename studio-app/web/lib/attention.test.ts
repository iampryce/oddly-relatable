import test from 'node:test';
import assert from 'node:assert/strict';
import {failedJobs, needsYou} from './attention.ts';

test('only the owner\'s decisions are listed, the most urgent first', () => {
  const list = needsYou([
    {id: 1, title: 'a', status: 'rendering'}, {id: 2, title: 'b', status: 'ready_to_publish'},
    {id: 3, title: 'c', status: 'awaiting_final_approval'}, {id: 4, title: 'd', status: 'published'}]);
  assert.deepEqual(list.map(s => s.id), [3, 2]);
  assert.equal(list[0].ask, 'Watch and approve the video');
});

test('a failed job that was run again later is not shown', () => {
  const jobs = [{id: 5, kind: 'render', status: 'failed', project_id: 1}, {id: 6, kind: 'render', status: 'completed', project_id: 1},
    {id: 4, kind: 'reframe', status: 'failed', project_id: 2}];
  assert.deepEqual(failedJobs(jobs).map(j => j.id), [4]);
});

import {groupOf} from './attention.ts';
test('each video belongs to exactly one filter', () => {
  assert.equal(groupOf('published'), 'posted');
  assert.equal(groupOf('ready_to_publish'), 'ready');
  assert.equal(groupOf('needs_framing_approval'), 'needs');
  assert.equal(groupOf('failed'), 'needs');
  assert.equal(groupOf('rendering'), 'working');
  assert.equal(groupOf('cancelled'), 'working');
});
