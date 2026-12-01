import {test} from 'node:test';
import assert from 'node:assert/strict';
import {overlayShapes, redoConfirmText, redoLabel, sheetButton, sheetConfirmText, sheetErrorText, sheetStatus} from './posesheet.ts';
import type {SheetView} from './posesheet.ts';

const V = (o: Partial<SheetView> = {}): SheetView => ({character: 1, name: 'Mia', pose_count: 18, poses: [], have: [], ready: false, price_usd: 0.711,
  per_pose: Array.from({length: 18}, (_, i) => ({pose: `p${i}`, refs: 2, usd: 0.0396})), redo_usd: {wave: 0.0396}, attempts: {wave: 1}, spent_usd: 0, cap_usd: 1.5,
  over_cap: false, model: 'm', approved: false, job: null, images: {}, anchors: {}, identity: 'bun', ...o});

test('the button shows the character name, the pose count and the price', () => {
  assert.equal(sheetButton(V()).label, "Make Mia's 18 poses · $0.71");
  assert.equal(sheetButton(V()).disabled, false);
  assert.match(sheetConfirmText(V()), /\$0\.71 for 18 poses of Mia.*\$0\.00 of its \$1\.50/);
});

test('status is one plain sentence at every step', () => {
  assert.equal(sheetStatus(V()), 'No pose sheet yet for Mia');
  assert.equal(sheetStatus(V({job: {id: 1, status: 'running', progress: {done: 3, total: 18}, error: ''}})), 'Drawing poses: 3 of 18 done…');
  assert.equal(sheetStatus(V({ready: true, per_pose: [], have: ['a']})), 'Ready for your review: check the poses, then approve');
  assert.equal(sheetStatus(V({ready: true, approved: true, per_pose: []})), 'Approved: used for every video with Mia');
  for (const s of [V(), V({ready: true}), V({ready: true, approved: true})]) assert.doesNotMatch(sheetStatus(s), /job|manifest|ledger/i);
});

test('over the cap the button is disabled and says why; a finished sheet offers Approve', () => {
  const b = sheetButton(V({over_cap: true, spent_usd: 1.4}));
  assert.equal(b.disabled, true);
  assert.match(b.why, /\$1\.50 limit.*\$1\.40 already spent/);
  assert.equal(sheetButton(V({ready: true, per_pose: []})).label, 'Approve the sheet');
  assert.equal(sheetButton(V({ready: true, approved: true, per_pose: []})).disabled, true);
});

test('a redo shows its price and counts the retry', () => {
  assert.equal(redoLabel(V(), 'wave'), 'Redo · $0.04');
  assert.match(redoConfirmText(V(), 'wave'), /try 2 for this pose.*approving again/);
});

test('the overlay draws the head, floor, hip, hands and box in image pixels', () => {
  const s = overlayShapes({head: {cx: 446, cy: 366, d: 357}, floor_y: 1126, feet_x: [500, 700], hip: [440, 812], hands: [[650, 662], [585, 712]], bbox: [10, 20, 30, 40]});
  assert.deepEqual(s.map(x => x.kind), ['circle', 'line', 'dot', 'dot', 'dot', 'rect']);
  assert.equal(overlayShapes(undefined).length, 0);
});

test('error text says what to do', () => {
  assert.match(sheetErrorText('WaveSpeed: save the WaveSpeed API key'), /Settings/);
  assert.match(sheetErrorText('this would pass the $1.50 cap for one character'), /Nothing was spent/);
});
