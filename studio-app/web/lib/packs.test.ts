import {test} from 'node:test';
import assert from 'node:assert/strict';
import {type PackFields, type PackPlatform, copyInto, fullCaption, hashtagsFrom, platformStatus, tagsFrom} from './packs.ts';

const fields: PackFields = {title: 'T', title_options: ['a'], caption: 'Hello', cta: 'Follow', hashtags: ['#a', '#b', '#c', '#d'], tags: ['x y'],
  pinned_comment: 'p', thumbnail_text: 'Just start', ai_disclosure: 'no', made_for_kids: false};
const p = (over: Partial<PackPlatform>): PackPlatform => ({id: 'tiktok', label: 'TikTok', cut: 'tall', title: 0, caption: 2200, caption_label: 'Caption',
  hashtags: 3, tags: 0, pinned_comment: 0, cover_text: false, kids: false, checklist: [], unverified: [], full_caption: '', problems: [], missing: [],
  has_video: true, approved: false, cover_url: '', cover_at: null,
  fields: {...fields, title: '', caption: '', cta: '', hashtags: [], ai_disclosure: null, made_for_kids: null}, ...over});

test('each platform shows one plain status', () => {
  assert.equal(platformStatus(p({approved: true})).tone, 'good');
  assert.match(platformStatus(p({has_video: false, cut: 'wide'})).text, /wide \(16:9\)/);
  assert.equal(platformStatus(p({problems: ['x'], missing: ['y']})).tone, 'bad');
  assert.equal(platformStatus(p({})).text, 'Waiting for you: approve');
});

test('typed hashtags and tags become lists, and the caption box is built like the server builds it', () => {
  assert.deepEqual(hashtagsFrom('habits, #focus  go'), ['#habits', '#focus', '#go']);
  assert.deepEqual(tagsFrom('a b, c ,'), ['a b', 'c']);
  assert.equal(fullCaption(fields), 'Hello\n\nFollow\n\n#a #b #c #d');
});

test('copying text to another platform keeps only what it has and never answers for the owner', () => {
  const t = copyInto(fields, p({}));
  assert.deepEqual([t.title, t.hashtags.length, t.pinned_comment, t.thumbnail_text, t.ai_disclosure, t.made_for_kids], ['', 3, '', '', null, null]);
});
