// P2: the shot card's quick actions. Copy prompt copies the stored prompt unchanged; Next shot; the zip note; one main button.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mainPrompt, mainQuickAction, nextShotLink, referencesZipHref, referencesZipNote} from './fromVideo.ts';
import {copyText} from './clipboard.ts';

const PIC = {name: 'p.png', size: 1, type: 'image/png', added_at: null, url: '/api/media/x'} as any;
// a real-looking prompt: the style lock first, the prefix on its own line, then the shot; odd spacing and quotes on purpose
const IMG = '  Bare round heads.\r\nOne single still frame, one picture only, no panels, no borders, no storyboard.\n"Tunde" holds the charger…  \n';
const VID = '\tAnimate the supplied start frame exactly as drawn.\n0–3 s: Tunde hides it. Tunde says: “Not mine.”\n\n';

test('Copy prompt picks the image prompt before the picture and the video prompt after, as the very same string', () => {
  const before = mainPrompt({image: null, image_prompt: IMG, video_prompt: VID});
  assert.equal(before.which, 'image');
  assert.equal(before.text, IMG);                 // byte for byte: spaces, line ends, quotes and dots kept
  assert.equal(before.label, 'Copy prompt (image)');
  const after = mainPrompt({image: PIC, image_prompt: IMG, video_prompt: VID});
  assert.deepEqual([after.which, after.text, after.label], ['video', VID, 'Copy prompt (video)']);
  assert.equal(mainPrompt({image: null, image_prompt: '', video_prompt: VID}).label, 'No image prompt yet');
  assert.equal(mainPrompt({image: PIC, image_prompt: IMG, video_prompt: ''}).label, 'No video prompt yet');
});

test('Copy changes nothing: the clipboard gets exactly the stored prompt, and the shot is untouched', async () => {
  const shot = {image: null, image_prompt: IMG, video_prompt: VID};
  const frozen = JSON.stringify(shot);
  const got: string[] = [];
  const nav = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', {value: {clipboard: {writeText: async (t: string) => { got.push(t); }}}, configurable: true});
  try {
    assert.equal(await copyText(mainPrompt(shot).text), true);
  } finally {
    if (nav) Object.defineProperty(globalThis, 'navigator', nav); else delete (globalThis as any).navigator;
  }
  assert.deepEqual(got, [IMG]);
  assert.equal(Buffer.from(got[0]).toString('hex'), Buffer.from(IMG).toString('hex'));
  assert.equal(JSON.stringify(shot), frozen);
});

test('one main button: Copy prompt before the picture and the clip, Approve when checking, Next shot when approved', () => {
  assert.equal(mainQuickAction({status: 'todo', image: null, clip: null}), 'copy');
  assert.equal(mainQuickAction({status: 'image_ready', image: PIC, clip: null}), 'copy');
  assert.equal(mainQuickAction({status: 'clip_ready', image: PIC, clip: PIC}), null);     // Approve is the main button
  assert.equal(mainQuickAction({status: 'approved', image: PIC, clip: PIC}), 'next');
  assert.equal(mainQuickAction({status: 'redo', image: PIC, clip: PIC}), 'copy');
});

test('Next shot goes to the following shot, or back to the shot list after the last one', () => {
  assert.deepEqual(nextShotLink(7, {next: 4}), {href: '/voiced/from-video/7/shot/4', label: 'Next shot (04) →'});
  assert.deepEqual(nextShotLink(7, {next: null}), {href: '/voiced/from-video/7', label: 'Back to the shot list'});
});

test('Download references: one zip link per shot, and a plain note on what is left out', () => {
  assert.equal(referencesZipHref(7, 3), '/api/from-video/projects/7/shots/3/references.zip');
  assert.equal(referencesZipNote(undefined), '');
  assert.equal(referencesZipNote({files: [], missing: [], drafts: []}), '');
  assert.equal(referencesZipNote({files: [], missing: ['Cake'], drafts: ['Jo']}), 'Cake has no picture yet: not in the zip. Jo is a draft, not locked.');
  assert.equal(referencesZipNote({files: [], missing: ['Cake', 'Bin', 'Van'], drafts: ['Jo', 'Ola']}),
    'Cake, Bin and Van have no picture yet: not in the zip. Jo and Ola are drafts, not locked.');
});

test('M4d: with a start frame that has a prompt, Copy prompt copies the frame prompt until there is a picture', () => {
  const fp = {id: 7, number: 2, shot: 1, text: 'Wide office, exactly.', sha256: 'x', frame: 'FRAME_01 Wide office', last_copied: false};
  const s: any = {image: null, image_prompt: 'Own prompt.', video_prompt: 'Video.', frame_prompt: fp};
  assert.deepEqual(mainPrompt(s), {which: 'image', text: 'Wide office, exactly.', label: 'Copy prompt (image)'});
  assert.equal(mainPrompt({...s, image: {name: 'a', size: 1, type: 'image/png', added_at: null, url: '/a'}}).text, 'Video.');
});
