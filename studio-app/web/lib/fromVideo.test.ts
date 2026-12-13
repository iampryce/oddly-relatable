import {test} from 'node:test';
import assert from 'node:assert/strict';
import {chatOpening, clock, correctionMessage, menuActive, nextAction, pasteSummary, progressText, projectMenu, statusTone, timeText} from './fromVideo.ts';
import {itemFromFromVideo, KIND_LABEL} from './home.ts';

test('times read like a clock', () => {
  assert.equal(clock(0), '0:00');
  assert.equal(clock(2.5), '0:02.5');
  assert.equal(clock(65), '1:05');
  assert.equal(timeText({start_s: 3, end_s: 6, seconds: 3}), '0:03–0:06 · 3 s');
  assert.equal(timeText({start_s: null, end_s: null, seconds: 2.5}), '2.5 s');
  assert.equal(timeText({start_s: null, end_s: null, seconds: null}), 'no time');
});

test('the correction message names the shot and the problem, and never contains a prompt', () => {
  const m = correctionMessage({number: 3}, '  Kay should be on the left.  ');
  assert.match(m, /^Please rewrite shot 03 only\./);
  assert.match(m, /What is wrong: Kay should be on the left\.\n/);
  assert.match(m, /Who speaks, Spoken line, Image prompt, Video prompt, Characters and Set/);
  assert.match(correctionMessage({number: 12}, ''), /\(describe the problem here\)/);
});

test('statuses: approved is green, redo is red, the rest wait for the owner', () => {
  assert.equal(statusTone('approved'), 'good');
  assert.equal(statusTone('redo'), 'bad');
  assert.equal(statusTone('todo'), 'warn');
  assert.equal(statusTone('clip_ready'), 'warn');
});

test('the one main button follows the shot', () => {
  const f = {name: 'a', size: 1, type: 'image/png', added_at: null, url: '/x'};
  assert.equal(nextAction({status: 'todo', image: null, clip: null}), 'image');
  assert.equal(nextAction({status: 'image_ready', image: f, clip: null}), 'clip');
  assert.equal(nextAction({status: 'image_ready', image: f, clip: f}), 'clip');      // a new picture needs a new clip
  assert.equal(nextAction({status: 'clip_ready', image: f, clip: f}), 'review');
  assert.equal(nextAction({status: 'approved', image: f, clip: f}), 'next');
  assert.equal(nextAction({status: 'redo', image: f, clip: f}), 'clip');
});

test('progress and paste summaries are plain words', () => {
  assert.equal(progressText({shots: 0, approved: 0, images: 0, clips: 0}), 'No shots yet');
  assert.equal(progressText({shots: 4, approved: 1, images: 3, clips: 2}), '4 shots · 1 approved · pictures 3 of 4 · clips 2 of 4');
  assert.equal(pasteSummary({added: [4], updated: [2], unchanged: [], found: 2, flags: []}),
    "Added shot 04; updated shot 02 (their pictures and clips are kept; the old text is in each shot's history).");
  assert.equal(pasteSummary({added: [], updated: [], unchanged: [], found: 0, flags: []}), 'No shots were found in this paste.');
});

test('a From video shot list shows on Home under Voiced Skit', () => {
  const NOW = Date.parse('2026-12-13T12:00:00Z');
  const item = itemFromFromVideo({id: 7, title: 'Plant test', step: 'shots', status: {tone: 'warn', text: 'Waiting for you: 2 of 3 shots to finish'},
    counts: {shots: 3}, created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-13T11:00:00Z'}, NOW);
  assert.equal(item.href, '/voiced/from-video/7');
  assert.equal(KIND_LABEL[item.kind], 'Voiced Skit · From video');
  assert.equal(item.hidden, false);
  const empty = itemFromFromVideo({id: 8, title: 'New shot list', step: 'setup', status: {tone: 'warn', text: 'x'}, counts: {shots: 0},
    created_at: '2026-12-10T00:00:00Z'}, NOW);
  assert.equal(empty.hidden, true);
});

test('the project menu lists only parts that exist, with counts', () => {
  const m = projectMenu({id: 4, counts: {shots: 6, approved: 0, images: 0, clips: 0}, references: [{} as any, {} as any], archived_shots: [{number: 2, line: ''}]}, 3);
  assert.deepEqual(m.map(i => [i.id, i.label, i.href, i.count]), [
    ['shots', 'Shot list', '/voiced/from-video/4', 6], ['refs', 'References', '/voiced/from-video/4/refs', 2],
    ['archived', 'Archived', '/voiced/from-video/4/archived', 4]]);
  assert.equal(projectMenu({id: 1, counts: {shots: 0, approved: 0, images: 0, clips: 0}}, 0)[2].count, 0);
});

test('the menu highlights the part the page belongs to', () => {
  assert.equal(menuActive('/voiced/from-video/4'), 'shots');
  assert.equal(menuActive('/voiced/from-video/4/shot/3'), 'shots');
  assert.equal(menuActive('/voiced/from-video/4/refs'), 'refs');
  assert.equal(menuActive('/voiced/from-video/4/archived'), 'archived');
});

test('the chat opening says what to paste and when', () => {
  const c = (shots: number) => ({shots, approved: 0, images: 0, clips: 0});
  assert.match(chatOpening({step: 'setup', counts: c(0)}), /^First give the shot list a name/);
  assert.match(chatOpening({step: 'paste', counts: c(0)}), /paste its whole answer here/);   // also after a paste that found no shots
  assert.match(chatOpening({step: 'shots', counts: c(4)}), /pictures and clips are kept/);
});
