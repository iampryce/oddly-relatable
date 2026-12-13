// M4b: the Copy log body, the Approve button's words, "Made from" with links, and the snapshot line.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {approveButton, copyLogBody, madeFromParts, olderPromptNote, promptVersionText, shortWhen, snapshotSummary} from './trace.ts';
import type {Snapshot, Upload} from './trace.ts';

const F = {name: 'a.png', size: 1, type: 'image/png', added_at: null, url: '/api/media/a'} as any;
const KAY = {version_id: 4, gid: 'chr_7f3a91c2', name: 'Kay', kind: 'character' as const, number: 2, locked: true};
const FLAT = {version_id: 9, gid: 'set_0b12aa4e', name: 'Flat', kind: 'set' as const, number: 1, locked: false};

test('Copy records the version shown on the card, and nothing when there is no prompt yet', () => {
  const t = {prompt_now: {image: {id: 31, number: 2, last_copied: 1}, video: null}};
  assert.deepEqual(copyLogBody(t, 'image'), {version_id: 31});
  assert.equal(copyLogBody(t, 'video'), null);
  assert.equal(copyLogBody({}, 'image'), null);
  assert.equal(promptVersionText(t, 'image'), 'version 2 · you last copied version 1');
  assert.equal(promptVersionText({prompt_now: {image: {id: 31, number: 2, last_copied: 2}, video: null}}, 'image'), 'version 2');
  assert.equal(promptVersionText(t, 'video'), '');
});

test('Approve is enabled only with both a picture and a clip, and says which is missing', () => {
  assert.deepEqual(approveButton({image: null, clip: null, status: 'todo'}), {label: 'Approve (add the picture and the clip first)', enabled: false});
  assert.deepEqual(approveButton({image: F, clip: null, status: 'image_ready'}), {label: 'Approve (add the clip first)', enabled: false});
  assert.deepEqual(approveButton({image: null, clip: F, status: 'clip_ready'}), {label: 'Approve (add the picture first)', enabled: false});
  assert.deepEqual(approveButton({image: F, clip: F, status: 'clip_ready'}), {label: 'Approve · Free', enabled: true});
  assert.deepEqual(approveButton({image: F, clip: F, status: 'approved'}), {label: '✓ Approved', enabled: false});
  assert.equal(approveButton({image: F, clip: F, status: 'redo'}).enabled, true);
});

const UP: Upload = {id: 5, kind: 'clip', attempt: 3, file: F, added_at: null, recorded: true, note: '', current: true, made_from: {
  prompt: {kind: 'video', id: 2, number: 1, sha256: 'x'}, newest_prompt: 2, older_prompt: true, picture: {id: 4, attempt: 2, recorded: true},
  characters: [KAY], sets: [FLAT], style_lock: {number: 3}, prefix: {kind: 'video_prefix', number: 1}}};

test('Made from lists each version with a link, and warns when the prompt changed after the copy', () => {
  assert.deepEqual(madeFromParts(UP), [
    {text: 'video prompt v1', href: '#prompt-video-v1'}, {text: 'picture attempt 2', href: '#upload-picture-2'},
    {text: 'Kay v2', href: '/voiced/library/item/chr_7f3a91c2'}, {text: 'Flat v1 (draft)', href: '/voiced/library/item/set_0b12aa4e'},
    {text: 'style lock v3'}, {text: 'video prefix v1'}]);
  assert.equal(olderPromptNote(UP), 'made from an older prompt (version 1)');
  assert.equal(olderPromptNote({...UP, made_from: {...UP.made_from!, older_prompt: false}}), '');
  const none = {...UP, kind: 'picture' as const, made_from: {...UP.made_from!, prompt: null, picture: null, style_lock: {studio: true}, characters: [], sets: [], prefix: null}};
  assert.deepEqual(madeFromParts(none), [{text: 'no image prompt copied'}, {text: 'studio style lock'}]);
  const old = {...UP, recorded: false, made_from: null, note: 'made from: not recorded (uploaded before 2026-12-13)'};
  assert.deepEqual(madeFromParts(old), [{text: 'made from: not recorded (uploaded before 2026-12-13)'}]);
});

test('the snapshot line names every version, in the plan\'s order', () => {
  const s: Snapshot = {id: 1, number: 1, created_at: '2026-12-13T13:02:00Z', created_by: 'owner', style_lock: {number: 2}, acting_bible: {number: 3},
    rules: {number: 1}, characters: [KAY], sets: [FLAT], image_prompt: {number: 4}, video_prompt: {number: 2},
    picture: {attempt: 2, file: F}, clip: {attempt: 3, file: F}, frozen: []};
  assert.equal(shortWhen('2026-12-13T13:02:00Z', 'Africa/Lagos'), '13 Dec, 14:02');
  assert.equal(snapshotSummary(s, 'Africa/Lagos'),
    'Approved 13 Dec, 14:02: style lock v2, bible v3, rules v1, Kay v2, Flat v1, image prompt v4, video prompt v2, picture 2, clip 3');
  assert.equal(snapshotSummary({...s, style_lock: {studio: true}, acting_bible: null, rules: null, sets: []}, 'UTC'),
    'Approved 13 Dec, 13:02: studio style lock, Kay v2, image prompt v4, video prompt v2, picture 2, clip 3');
});

test('M4d: a shot on a frame copies the frame prompt, waits for the frame Approve, and Made from names the frame', () => {
  const fp = {id: 77, number: 2, shot: 1, text: 'Wide office.', sha256: 'x', frame: 'FRAME_01 Wide office', last_copied: false};
  const t = {prompt_now: {image: {id: 31, number: 1, last_copied: null}, video: {id: 32, number: 1, last_copied: null}}, frame_prompt: fp};
  assert.deepEqual(copyLogBody(t, 'image'), {version_id: 77});
  assert.deepEqual(copyLogBody(t, 'video'), {version_id: 32});
  assert.equal(promptVersionText(t, 'image'), "from FRAME_01 Wide office: shot 01's version 2");
  assert.equal(promptVersionText({...t, frame_prompt: {...fp, last_copied: true}}, 'image'), "from FRAME_01 Wide office: shot 01's version 2 · you copied it here");
  assert.deepEqual(approveButton({image: F, clip: F, status: 'clip_ready', approve_problem: 'Approve (approve FRAME_01 first)'}),
    {label: 'Approve (approve FRAME_01 first)', enabled: false});
  const u: Upload = {...UP, frame: {id: 1, label: 'FRAME_01', full_label: 'FRAME_01 Wide office', locked: true}};
  assert.deepEqual(madeFromParts(u)[2], {text: 'FRAME_01 Wide office (approved)', href: '#start-frame'});
});
