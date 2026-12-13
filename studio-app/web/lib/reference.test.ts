// M4c: the reference page's helpers, its "· Free" buttons, and that the page and its parts call only the studio's own API.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {REFERENCE_BUTTONS, frameAt, readOut, sheetRange, stepFrame, timecode, waveformPath} from './reference.ts';

test('timecode, frames and one-frame steps', () => {
  assert.equal(timecode(0), '0:00.00');
  assert.equal(timecode(63.2), '1:03.20');
  assert.equal(frameAt(1, 25), 25);
  assert.equal(frameAt(1, null), 30);                       // ffprobe gave no fps: 30 assumed, and the page says so
  assert.equal(stepFrame(1, 1, 25, 18), 26 / 25);
  assert.equal(stepFrame(1, -1, 25, 18), 24 / 25);
  assert.equal(stepFrame(0, -1, 25, 18), 0);                 // never before the start
  assert.equal(stepFrame(17.99, 1, 25, 18), 18 - 1 / 25);    // never past the last frame
});

test('the read-out says duration, fps, size and aspect ratio', () => {
  assert.deepEqual(readOut({duration_s: 18, fps: 25, width: 160, height: 90, aspect: '16:9'}), ['0:18.00 long', '25 fps', '160×90', 'aspect 16:9']);
  assert.deepEqual(readOut({duration_s: 4, fps: null, width: 1080, height: 1920, aspect: '9:16'}),
    ['0:04.00 long', 'fps not given by ffprobe (one-frame steps assume 30)', '1080×1920', 'aspect 9:16']);
});

test('the waveform is drawn from the stored peaks, one bar each, mirrored', () => {
  assert.equal(waveformPath([], 100, 40), '');
  assert.equal(waveformPath([100, 0, 50], 30, 40), 'M5 0V40M15 19.5V20.5M25 10V30');
  assert.equal(sheetRange({start_s: 16, end_s: 18}), '0:16.00 – 0:18.00');
});

test('every button says Free, and the page calls only the studio API (no outside address, no other site)', () => {
  assert.ok(Object.values(REFERENCE_BUTTONS).every(l => l.endsWith('· Free')));
  for (const f of ['../app/(studio)/voiced/from-video/[id]/reference/page.tsx', '../components/Reference.tsx', './reference.ts']) {
    const src = readFileSync(new URL(f, import.meta.url), 'utf8');
    assert.ok(!/https?:\/\//.test(src), `${f} names an outside address`);
    assert.ok(!/fetch\(|XMLHttpRequest|WebSocket|sendBeacon|window\.open/.test(src), `${f} makes its own network call`);
  }
});
