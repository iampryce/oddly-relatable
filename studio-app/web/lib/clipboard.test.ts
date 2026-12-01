import {test} from 'node:test';
import assert from 'node:assert/strict';
import {copyText} from './clipboard.ts';

test('copyText reports failure (so the screen can show the text to copy by hand) when no clipboard route exists', async () => {
  assert.equal(await copyText('some prompt'), false);       // node has no clipboard and no document
});
