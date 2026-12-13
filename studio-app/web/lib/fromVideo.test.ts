import {test} from 'node:test';
import assert from 'node:assert/strict';
import {characterSheet, chatOpening, clock, lockProblem, shotLockText, voiceText, correctionMessage, mediaCounts, mediaItems, menuActive, nextAction, pasteSummary, progressText, projectMenu, statusTone, tabActive, timeText} from './fromVideo.ts';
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

const f = (name: string, at: string | null) => ({name, size: 1000, type: 'image/png', added_at: at, url: `/u/${name}`});
const MP: any = {id: 4, counts: {shots: 2, approved: 0, images: 1, clips: 1}, archived_shots: [{number: 9, line: ''}],
  shots: [{number: 1, image: f('s1.png', '2026-12-01T10:00:00Z'), clip: f('s1.mp4', '2026-12-03T10:00:00Z')}, {number: 2, image: null, clip: null}],
  references: [{id: 7, name: 'Kay', kind: 'character', picture: f('kay.png', '2026-12-02T10:00:00Z')}, {id: 8, name: 'Kitchen', kind: 'set', picture: null}]};

test('the project menu lists only parts that exist, with counts', () => {
  const m = projectMenu(MP, 3);
  assert.deepEqual(m.map(i => [i.id, i.label, i.href, i.count, i.tab]), [
    ['shots', 'Shot list', '/voiced/from-video/4', 2, true], ['media', 'All media', '/voiced/from-video/4/media', 3, true],
    ['images', 'Images', '/voiced/from-video/4/images', 2, false], ['clips', 'Clips', '/voiced/from-video/4/clips', 1, false],
    ['refs', 'Characters', '/voiced/from-video/4/refs', 2, true], ['uploads', 'Uploads', '/voiced/from-video/4/uploads', 3, false],
    ['archived', 'Archived', '/voiced/from-video/4/archived', 4, true]]);
  assert.equal(projectMenu({id: 1, counts: {shots: 0, approved: 0, images: 0, clips: 0}}, 0).at(-1)!.count, 0);
});

test('the menu highlights the part the page belongs to', () => {
  assert.equal(menuActive('/voiced/from-video/4'), 'shots');
  assert.equal(menuActive('/voiced/from-video/4/shot/3'), 'shots');
  assert.equal(menuActive('/voiced/from-video/4/refs'), 'refs');
  assert.equal(menuActive('/voiced/from-video/4/archived'), 'archived');
  assert.equal(menuActive('/voiced/from-video/4/clips'), 'clips');
  assert.equal(menuActive('/voiced/from-video/4/uploads'), 'uploads');
  assert.equal(tabActive('clips'), 'media');
  assert.equal(tabActive('refs'), 'refs');
});

test('media views list the files already added, without inventing any', () => {
  const keys = (k: any) => mediaItems(MP, k).map(m => m.key);
  assert.deepEqual(keys('media'), ['s1i', 's1c', 'r7']);
  assert.deepEqual(keys('images'), ['s1i', 'r7']);
  assert.deepEqual(keys('clips'), ['s1c']);
  assert.deepEqual(keys('uploads'), ['s1c', 'r7', 's1i']);           // newest first
  const clip = mediaItems(MP, 'clips')[0];
  assert.equal(clip.poster, '/u/s1.png');
  assert.equal(clip.href, '/voiced/from-video/4/shot/1');
  assert.equal(mediaItems(MP, 'images')[1].what, 'character');
  assert.deepEqual(mediaCounts(MP), {media: 3, images: 2, clips: 1, uploads: 3});
  assert.deepEqual(mediaItems({id: 1}, 'media'), []);
});

test('the chat opening says what to paste and when', () => {
  const c = (shots: number) => ({shots, approved: 0, images: 0, clips: 0});
  assert.match(chatOpening({step: 'setup', counts: c(0)}), /^First give the shot list a name/);
  assert.match(chatOpening({step: 'paste', counts: c(0)}), /paste its whole answer here/);   // also after a paste that found no shots
  assert.match(chatOpening({step: 'shots', counts: c(4)}), /pictures and clips are kept/);
});

test('a character locks only with its full-body picture and what identifies it', () => {
  const pic = {name: 'k.png', size: 1, type: 'image/png', added_at: null, url: '/k'};
  assert.equal(lockProblem({name: 'Kay', kind: 'character', picture: null, description: 'red cap'}), 'Add the full-body picture first.');
  assert.match(lockProblem({name: 'Kay', kind: 'character', picture: pic, description: '  '}), /^Write what identifies Kay \(headwear/);
  assert.equal(lockProblem({name: 'Kay', kind: 'character', picture: pic, description: 'red cap'}), '');
  assert.equal(lockProblem({name: 'Flat', kind: 'set', picture: pic, description: ''}), '');
  assert.equal(lockProblem({name: 'Flat', kind: 'set', picture: null}), 'Add the picture of the set first.');
});

test('the character sheet holds the style lock and only the locked characters', () => {
  const refs: any[] = [{name: 'Kay', kind: 'character', description: 'red cap, green torso', locked: true},
    {name: 'Rob', kind: 'character', description: 'grey beanie', locked: false}, {name: 'Flat', kind: 'set', description: '', locked: true}];
  const t = characterSheet('Bare round heads. No hair.', refs);
  assert.equal(t, 'Style lock (keep it in every image and video prompt):\nBare round heads. No hair.\n\n' +
    'Locked characters and sets (I attach their pictures; keep them exactly as they are):\n- Kay (character): red cap, green torso\n- Flat (set)');
  assert.equal(characterSheet('', []), '');
  assert.equal(shotLockText('', [{name: 'Rob', ref: refs[1]}, {name: 'Kitchen', ref: null}, {name: 'Kay', ref: refs[0]}]),
    'Locked characters and sets (I attach their pictures; keep them exactly as they are):\n- Kay (character): red cap, green torso');
});

test('the voice reads in plain words', () => {
  assert.equal(voiceText(null), 'No voice yet');
  assert.equal(voiceText({source: 'upload', name: 'kay.m4a', size: 1, type: 'audio/mp4', added_at: null, url: '/v'}), 'Your recording: kay.m4a');
  assert.equal(voiceText({source: 'library', id: 'a', label: 'Warm Kay', gender: 'her', description: ''}), 'Voice library: Warm Kay');
});
