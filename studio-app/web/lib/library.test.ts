import {test} from 'node:test';
import assert from 'node:assert/strict';
import {bibleLabel, fieldLabel, itemHref, libraryHref, lockProblem, refLibraryText, sourceText, textFields, usedByText, versionLabel} from './library.ts';
import {pasteSummary} from './fromVideo.ts';

test('versions are labelled by number and status', () => {
  assert.equal(versionLabel({number: 2, status: 'locked'}), 'Version 2 · Locked');
  assert.equal(versionLabel({number: 3, status: 'draft'}), 'Version 3 · Draft, not yet locked');
  assert.equal(sourceText('step1 paste'), 'from a Step 1 paste');
  assert.equal(sourceText('copied from version 2'), 'copied from version 2');
  assert.equal(sourceText('typed'), 'made here');
});

test('characters and sets show their own fields', () => {
  assert.deepEqual(textFields('character'), ['description', 'headwear', 'accessories', 'torso_colour', 'sheet_prompt']);
  assert.deepEqual(textFields('set'), ['description', 'sheet_prompt', 'set_notes']);
  assert.equal(fieldLabel('set', 'sheet_prompt'), 'Room prompt');
  assert.equal(fieldLabel('character', 'sheet_prompt'), 'Character sheet prompt');
  assert.equal(libraryHref('set'), '/voiced/library/sets');
  assert.equal(itemHref('chr_0a1b2c3d'), '/voiced/library/item/chr_0a1b2c3d');
});

test('a version locks only with its picture and, for a character, one identity text', () => {
  const pic = {name: 'k.png', size: 1, type: 'image/png', added_at: null, url: ''};
  const empty = {picture: null, description: '', headwear: '', accessories: '', torso_colour: ''};
  assert.match(lockProblem('character', 'Kay', empty), /full-body picture of Kay/);
  assert.match(lockProblem('set', 'Kitchen', empty), /picture of the set/);
  assert.match(lockProblem('character', 'Kay', {...empty, picture: pic}), /identifies Kay/);
  assert.equal(lockProblem('character', 'Kay', {...empty, picture: pic, torso_colour: 'green'}), '');
  assert.equal(lockProblem('set', 'Kitchen', {...empty, picture: pic}), '');
});

test('used-by and project-card texts', () => {
  assert.equal(usedByText([]), 'Not used by a project');
  assert.equal(usedByText([{project_id: 1, title: 'Plant test', ref_id: 3, name: 'Kay', version: 2, project_archived: false},
    {project_id: 2, title: '', ref_id: 9, name: 'Kay', version: 1, project_archived: false}]), 'Used by 2 projects (Plant test: v2; Untitled: v1)');
  assert.equal(refLibraryText({gid: 'chr_1', item_id: 1, version_id: 4, number: 2, status: 'locked', versions: 4, newer_locked: [3], newer_drafts: [4]}),
    'Uses version 2 (locked) · newer locked: v3 · newer draft: v4');
  assert.equal(bibleLabel(null), 'No acting bible chosen for this project yet');
  assert.equal(bibleLabel({number: 3, approved_at: null}), 'Acting bible version 3 (not approved)');
  assert.match(bibleLabel({number: 2, approved_at: '2026-12-13T10:00:00Z'}), /^Acting bible version 2 \(approved 13 Dec 2026\)$/);
});

test('a Step 1 paste that differs is reported as a new draft, never as a change', () => {
  assert.equal(pasteSummary({added: [], updated: [], unchanged: [], found: 0, flags: [], step1: true, refs_added: ['Rob'],
    refs_drafts: [{name: 'Kay', number: 3, uses: 2}], refs_unchanged: ['Flat living room']}),
    'Step 1 answer: added Rob to Characters; Kay: new draft version 3, not yet locked (this project still uses version 2); Flat living room unchanged.');
});
