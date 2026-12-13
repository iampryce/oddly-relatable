// M10a: the Build full video button (the server's words, Free), one plain status per build, and what each piece is.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {buildButton, buildStatus, pieceText} from './assemble.ts';

test('the button says what is missing, or Build full video · Free', () => {
  const missing = 'Build full video (shots 03 and 05 have no approved clip)';
  assert.deepEqual(buildButton({ready: false, button: missing, running: false}), {label: missing, enabled: false});
  assert.deepEqual(buildButton({ready: true, button: 'Build full video · Free', running: false}), {label: 'Build full video · Free', enabled: true});
  assert.match(buildButton({ready: true, button: 'Build full video · Free', running: false}).label, /· Free$/);
  assert.deepEqual(buildButton({ready: false, button: 'Build full video (shot 06 has no length)', running: false}),
    {label: 'Build full video (shot 06 has no length)', enabled: false});
  assert.equal(buildButton({ready: true, button: 'Build full video · Free', running: true}).enabled, false);
  assert.equal(buildButton({ready: true, button: 'Build full video · Free', running: false}, true).label, 'Queuing…');
});

test('each build has one plain status', () => {
  assert.deepEqual(buildStatus({status: 'queued', error: '', duration_s: null, audio: null}), {text: 'Waiting for the worker', tone: 'busy'});
  assert.equal(buildStatus({status: 'failed', error: "Shot 04's clip is 2.6 s, its length is 3.0 s.", duration_s: null, audio: null}).text,
    "Failed: Shot 04's clip is 2.6 s, its length is 3.0 s.");
  assert.equal(buildStatus({status: 'done', error: '', duration_s: 4.5, audio: null}).text, "Done · 4.5 s · the clips' own sound");
  assert.equal(buildStatus({status: 'done', error: '', duration_s: 4.5, audio: {name: 'voice.m4a', sha256: 'a', seconds: 4}}).text,
    'Done · 4.5 s · voice track voice.m4a');
  assert.equal(pieceText({shot: 3, snapshot_id: 9, clip_upload_id: 4, clip_sha256: 'abcdef0123456789', clip_name: 'c3.mp4', length_s: 2, used_s: 2, clip_seconds: 3.04}),
    'Shot 03: first 2.00 s of c3.mp4 (3.0 s), snapshot 9, sha256 abcdef012345…');
});

test('the Build full video section calls nothing outside the studio', () => {
  for (const f of ['lib/assemble.ts', 'lib/frames.ts', 'app/(studio)/voiced/from-video/[id]/frames/page.tsx', 'components/Assemble.tsx']) {
    const src = readFileSync(new URL(`../${f}`, import.meta.url), 'utf8');
    assert.doesNotMatch(src, /https?:\/\/|window\.open/, f);
  }
});
