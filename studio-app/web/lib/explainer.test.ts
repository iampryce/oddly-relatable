import {test} from 'node:test';
import assert from 'node:assert/strict';
import {defaultPlatforms, editBeatSeconds, editCharacter, editPanelSet, editStep, flagFor, flagsByPlace, progressPct,
  trackFormErrors, waveformPath} from './explainer.ts';

const story = {beats: [{beat: 1, seconds: 4, steps: {room: [{who: 'leo', action: 'pick_up', emotion: 'calm'}]}}],
  characters: {leo: {spec_version: 1}}, panels: [{id: 'room', set: 'plain'}]};

test('flags are grouped by beat and found per step', () => {
  const flags = [{where: 'beats[0].room[0]', kind: 'new_action_needed', message: 'x'},
    {where: 'characters.leo.hair.type', kind: 'character', message: 'y'}, {where: 'style', kind: 'unsupported_style', message: 'z'}];
  assert.deepEqual(flagsByPlace(flags).map(([k, v]) => [k, v.length]), [['Beat 1', 1], ['Character leo', 1], ['style', 1]]);
  assert.equal(flagFor(flags, 0, 'room', 0)?.kind, 'new_action_needed');
  assert.equal(flagFor(flags, 0, 'room', 1), undefined);
});

test('story edits return a new story and leave the old one alone', () => {
  const s2 = editStep(story, 0, 'room', 0, {action: 'carry', emotion: 'happy'});
  assert.equal(s2.beats[0].steps.room[0].action, 'carry');
  assert.equal(story.beats[0].steps.room[0].action, 'pick_up');
  assert.equal(editBeatSeconds(story, 0, 6).beats[0].seconds, 6);
  assert.equal(editCharacter(story, 'mia', {spec_version: 1}).characters.mia.spec_version, 1);
  assert.equal(editPanelSet(story, 'room', 'modern_studio').panels[0].set, 'modern_studio');
  assert.equal(editStep(story, 3, 'room', 0, {action: 'x'}), story);
});

test('progress, waveform and the licence form', () => {
  assert.equal(progressPct({id: 1, status: 'running', progress: {frames_done: 48, frames: 96}, error: ''}), 50);
  assert.equal(progressPct({id: 1, status: 'succeeded', progress: {}, error: ''}), 100);
  assert.equal(progressPct(null), null);
  assert.equal(waveformPath([0, 1], 10, 10), 'M2.5 5.0V5.0M7.5 0.0V10.0');
  assert.deepEqual(trackFormErrors({title: '', source: 'pixabay', licence_url: '', platforms: []}).length, 3);
  assert.deepEqual(trackFormErrors({title: 't', source: 'youtube_audio_library', licence_url: 'https://x', platforms: ['tiktok']}),
    ['A YouTube Audio Library track is always allowed on YouTube.']);
  assert.deepEqual(defaultPlatforms('youtube_audio_library'), ['youtube']);
  assert.deepEqual(defaultPlatforms('pixabay'), ['youtube', 'tiktok', 'facebook']);
});
