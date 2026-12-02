import {test} from 'node:test';
import assert from 'node:assert/strict';
import {channelHandles, moveConfirmText, noHandlesNote} from './channels.ts';
import type {Channel} from './channels.ts';

const ch: Channel = {id: 1, studio_id: 'stick-man', slug: 'mister-archibald', name: 'Mister Archibald', youtube: '@a', tiktok: '', facebook: ' fb.com/a ', end_card_text: '', caption_style: 'plain'};

test('only the handles a channel has set are listed', () => {
  assert.deepEqual(channelHandles(ch), ['YouTube @a', 'Facebook fb.com/a']);
  assert.match(noHandlesNote({...ch, youtube: '', facebook: ''}), /No handles are set for Mister Archibald/);
  assert.equal(noHandlesNote(ch), '');
});

test('the move confirm names the new channel', () => {
  assert.match(moveConfirmText({...ch, name: 'Other'}), /Move this video to Other\?/);
});
