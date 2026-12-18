import test from 'node:test';
import assert from 'node:assert';
import {obtainable, selectable, stillPicking} from './picking.ts';

test('the results stay the current step until there is a clip for each scene', () => {
  const s = {script: {}, scene_plan: [1, 2, 3]};
  assert.ok(stillPicking(s, 1));
  assert.ok(!stillPicking(s, 3));
  assert.ok(!stillPicking({script: {scenes: [1]}, scene_plan: [1, 2]}, 1));
});

test('only clips that may be downloaded can be ticked', () => {
  const c = {status: 'found', downloads: true, rights: {status: 'allowed'}};
  assert.ok(selectable(c));
  assert.ok(!selectable({...c, status: 'approved'}));
  assert.ok(!selectable({...c, downloads: false}));
  assert.ok(!selectable({...c, rights: {status: 'permission_required'}}));
  assert.ok(selectable({...c, rights: {status: 'permission_required'}, permission: {confirmed_by: 'admin'}}));
  assert.ok(!selectable({...c, acquisition: {blocked: true}}));
});

test('look-only results are not counted as ones you can have', () => {
  const c = {status: 'found', downloads: false, rights: {status: 'permission_required'}};
  assert.ok(!obtainable(c));
  assert.ok(obtainable({status: 'approved', downloads: true, rights: {status: 'allowed'}}));
});
