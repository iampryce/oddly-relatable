// M4d: the frame's status, who uses it, its Approve button, the replace note and the voice track line.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {approveFrameButton, frameStatus, replaceNote, usedByText, voiceTrackText} from './frames.ts';

const PIC = {name: 'wide.png', size: 1, type: 'image/png', added_at: null, url: '/u/wide.png'};

test('a frame says whether it is approved, and which shots use it', () => {
  assert.deepEqual(frameStatus({locked: true}), {text: 'Approved and locked', tone: 'good'});
  assert.deepEqual(frameStatus({locked: false}), {text: 'Draft, not yet approved', tone: 'warn'});
  assert.equal(usedByText([1, 3, 4]), 'Used by shots 01, 03 and 04');
  assert.equal(usedByText([2]), 'Used by shot 02');
  assert.equal(usedByText([]), 'No shot uses it yet');
  assert.equal(usedByText([1, 3], 3), 'Also used by shot 01');
  assert.equal(usedByText([3], 3), 'Only this shot uses it');
});

test('Approve this frame needs a picture, says Free, and a locked frame has no button', () => {
  assert.deepEqual(approveFrameButton({locked: false, picture: null}), {label: 'Approve this frame (add its picture first)', enabled: false});
  assert.deepEqual(approveFrameButton({locked: false, picture: PIC}), {label: 'Approve this frame · Free', enabled: true});
  assert.deepEqual(approveFrameButton({locked: true, picture: PIC}), {label: '✓ Approved and locked', enabled: false});
  assert.equal(replaceNote({locked: false, used_by: [1, 2]}), 'A new picture reaches every shot that uses this frame (01 and 02).');
  assert.equal(replaceNote({locked: false, used_by: [1]}), '');
  assert.match(replaceNote({locked: true, used_by: [1]}), /never change/);
});

test('the voice track line gives the name, the length and the kept tracks', () => {
  assert.equal(voiceTrackText(null), 'No voice track yet. Add one to lay it over the full video (optional).');
  const v = {label: 'x', track: {...PIC, name: 'voice.m4a', sha256: 'a', seconds: 31.24}, history: [{...PIC, replaced_at: null}]};
  assert.equal(voiceTrackText(v), 'voice.m4a · 31.2 s · 1 earlier track kept');
});
