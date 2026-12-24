# Speech and subtitles

How Barnaby Studio hears a clip, how the owner checks the words, and how approved subtitles reach the video.

## The idea in one paragraph

A clip's subtitles come from the clip's **own sound**, heard on its own (a 54-second clip is a 54-second job, never the
whole film). The words come back with a time each. The owner reads them against the video, fixes what is wrong, and
approves. Only approved words are drawn on the video. The studio never spreads words evenly over time to fake a timing
and never approves anything by itself.

## Architecture

```
owner / API ──POST …/transcribe──▶ ClipTranscript row (queued) ──▶ job "speech" ──▶ worker
                                                                      │
        storage ──source file──▶ ffmpeg cuts only the clip's seconds ─┤  (16 kHz mono, pieces of 300 s, 3 s overlap)
                                                                      ▼
                                      provider (faster-whisper | whisperx)  → segments + words
                                                                      ▼
                 words (source seconds) ─▶ cues ─▶ QC report ─▶ status "review" ─▶ owner edits ─▶ owner approves
                                                                                                      │
                                    timeline clip: subs[] with a time for every word + subtitles{state}◀┘
                                                                      ▼
                                           renderer draws exactly those lines (highlight on the spoken word)
```

| Piece | File |
|---|---|
| Provider interface, faster-whisper, whisperx | `api/oddstudio/speech/providers.py` |
| Time conversions (source / clip / final) | `api/oddstudio/speech/timing.py` |
| Cue generator (grouping, limits, merge, split) | `api/oddstudio/speech/cues.py` |
| Quality checks | `api/oddstudio/speech/qc.py` |
| Workflow: start, job, edit, approve | `api/oddstudio/speech/service.py` |
| HTTP routes | `api/oddstudio/routes_speech.py` |
| Review page | `web/app/(studio)/speech/[id]/page.tsx` |
| Table | `clip_transcripts` (migration `0042`) |

### Times

Every time in a transcript is in **seconds of the source file**, so trimming a clip never moves a word. `timing.py`
converts between the three clocks: source (file), clip (from the clip's start; what the engine reports and what the renderer
uses) and final (in the finished video, given the clip's place in the timeline layout). Each conversion is tested, including
a round trip at 5432.2 s.

### The three states a video's subtitles can be in

The timeline stores, for each clip with sound, a `subtitles` state:

| State | Meaning | Rendering |
|---|---|---|
| none (older clips) | words as first heard, never checked | works as before; the API reports it as **unverified** |
| `off` | the owner turned subtitles off for this clip | no subtitles; the clip's own sound is kept |
| `pending` | the speech is being heard (or failed) | **blocked**: "subtitles are not ready" |
| `review` | heard, waiting for the owner | **blocked** |
| `approved` | the owner approved these exact lines | drawn as approved |

An approved clip that is later trimmed *inside* the transcribed part stays in sync (words outside the clip are dropped, the
rest keep their times). If the clip is stretched *outside* the transcribed part it is reported **stale** and blocks the render
until the subtitles are made again. The whole-video setting "captions off" disables all of this.

### Providers

`SPEECH_PROVIDER` chooses the engine; each engine hears one audio file and returns segments, each with words and times, or
with no words when the engine could not place them in time. Text with no timing becomes a cue marked **not timed**: the
review page shows it, QC reports it, and it cannot be approved until the owner removes it or adds the words with times.

* `faster-whisper` (default). Already in the studio image. CPU is enough. Word times come from the model itself.
* `whisperx` (optional). Whisper plus a separate alignment model, which times words more tightly. It is **not** in the default
  image (it pulls in PyTorch, several GB). To use it, build a worker image that adds it:
  `pip install whisperx torch torchaudio` (CPU wheels: `--extra-index-url https://download.pytorch.org/whl/cpu`; pin a torch/torchaudio pair that WhisperX's pyannote supports, because the newest pair failed to import when tried), then set
  `SPEECH_PROVIDER=whisperx` on the worker only. Speaker labels need a diarization model and a Hugging Face token; this version
  does not enable diarization, so `speaker` stays empty.

Adding another engine means writing a class with `transcribe(audio, language, progress, deadline) -> Heard` and registering it
in `PROVIDERS`.

### Settings (environment of the worker)

| Variable | Default | |
|---|---|---|
| `SPEECH_PROVIDER` | `faster-whisper` | `faster-whisper` or `whisperx` |
| `SPEECH_MODEL` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3`… larger is slower and more accurate |
| `SPEECH_DEVICE` | `cpu` | `cuda` uses a GPU if the worker has one. A GPU is never required |
| `SPEECH_COMPUTE_TYPE` | int8 on cpu, float16 on cuda | |
| `SPEECH_VAD` | `true` | skips non-speech. Turn off if quiet speech is being dropped |
| `SPEECH_TIMEOUT_SECONDS` | `1800` | a job that runs past this is stopped |
| `SPEECH_RETRIES` | `2` | tries again after an engine crash, with a short wait |
| `WHISPER_CACHE` | (data volume) | where models are kept; they download once |

Language is detected automatically unless the request names one (`{"language": "fr"}`).

### Cost and capacity

No new paid service and no new cloud dependency: both engines run on the studio server. The cost is CPU time. Measured with
the default `base` model on this server's image: a 9-second clip took about 68 s in a fresh container, which includes downloading and loading the model for the first
time (the model is kept in the data volume afterwards); the time with the model already loaded was not measured. Clips are heard one at a time by the worker (the worker already runs
one job at a time and is limited to 3 CPUs and 4 GB), so several clips queue rather than competing. A larger model needs more
memory: `small` needs roughly 1 GB more than `base`, `medium` roughly 3 GB. For a GPU, run the worker on a CUDA machine and set
`SPEECH_DEVICE=cuda`.

## API

All under `/api/speech`, signed in as the owner like every other route.

| Method and path | What |
|---|---|
| `GET /stories/{id}/clips/{clip}` | state of the clip's subtitles + latest transcript (no words) + `timeline_version` |
| `POST /stories/{id}/clips/{clip}/transcribe` `{language?, retry?}` | start hearing the clip; the same request twice returns the same job |
| `POST /stories/{id}/clips/{clip}/disable` | no subtitles on this clip |
| `GET /transcripts/{id}` | words, cues, QC, status, revision |
| `GET /transcripts/{id}/words` | the words |
| `PATCH /transcripts/{id}/words` `{revision, edits}` | edit/add/delete words, dismiss untimed text |
| `POST /transcripts/{id}/cues/generate` `{revision, settings}` | cut the cues again from the words (no re-hearing) |
| `POST /transcripts/{id}/cues/edit` `{revision, op: merge\|split, cue, word?}` | join or split cues |
| `GET /transcripts/{id}/qc` | the quality report |
| `POST /transcripts/{id}/approve` `{revision, reviewed: true, timeline_version?}` | the owner approves |
| `POST /transcripts/{id}/retry` | hear it again |

Job status and cancel use the existing `/api/jobs` routes (job kind `speech`). Every edit carries the transcript `revision`
it was made against; a stale one is refused ("reload and make your edit again"). Approving also accepts the `timeline_version`
that was read, so it is refused if the timeline changed in the meantime. There is intentionally no connector (MCP) tool that
approves.

### Quality checks

Status is `passed`, `needs_review` or `failed`. **Failed** blocks approval: no speech, a word that ends before it starts,
words overlapping, times outside the clip, empty words or cues, overlapping cues. **Needs review** lists what to look at:
low confidence, a word that is very short or very long, a long gap with no words, a word repeated three times, duplicate
cues, cues too long for a phone, text that could not be timed. Words the owner has edited are no longer "uncertain".

### Cue rules (defaults, adjustable per transcript)

At most 4 words and 28 letters; a cue breaks at a sentence end, at a pause of 0.6 s or more, and after a comma once it is half
full; a stray word is joined to its neighbour when it fits; a cue is held at least 0.5 s when there is room, never past the
next cue's start; no two cues overlap. The words' own times are never changed by cue-cutting.

## Review workflow (what the owner does)

1. In the editor, select a clip with sound and press **Subtitles** (or open `/speech/{story}?clip=clip1`).
2. **Make checked subtitles.** Wait for the job.
3. Watch the clip. Click any word to jump to it. Words with a coloured underline need a look; the **Checks** panel lists
   everything and jumps to it.
4. Fix words, times (type them, or use "Starts here/Ends here" on the video), join or split subtitles, or change the limits
   and **Cut them again**.
5. Tick "I watched the clip and read these subtitles", press **Approve**. Then preview the full video in the editor.

Editing an approved transcript sends it back to review; the approved lines stay on the timeline until the new version is
approved. The headline, clip text overlay, caption styles, and the clip's original sound are never touched.

## Local development

```
cd studio-app/api
python -m unittest tests.test_speech            # engine stand-in; FFmpeg, queue, DB, timeline, renderer are real
SPEECH_REAL_TEST=1 python -m unittest tests.test_speech_real   # real engine on speech made by Piper (downloads a model)
```

## Troubleshooting

* *"speech could not be transcribed: faster-whisper is not installed"* — the worker image is missing it; rebuild from the
  Dockerfile.
* *"the whisperx provider is not installed"* — see Providers; the default image does not include it.
* *Job fails with "took longer than…"* — raise `SPEECH_TIMEOUT_SECONDS` or use a smaller model.
* *No speech found in a clip that clearly has speech* — set `SPEECH_VAD=false`, or use a larger model; the clip may be
  mostly music.
* *Words are a little early or late* — Whisper's own word times can be off by a few tenths of a second, most often on the
  first word. Fix them in the review page, or use WhisperX for tighter alignment.
* *"not ready" when rendering* — a clip's subtitles are pending or in review: approve them, or turn them off for the clip.

## What is not verified

Verified here: the whole studio path with a stand-in engine, and the `faster-whisper` engine on real (Piper-made) speech.
**WhisperX was tried and did not run**: `pip install whisperx` (3.7.2) with the newest CPU torch/torchaudio (2.11) installed, but importing it failed (`torchaudio` has no `AudioMetaData`; its pyannote dependency needs an older torchaudio). The provider code is written against WhisperX's documented API and has never produced a transcript. Before relying on it, install a matching torch/torchaudio pair in a separate worker image and run `SPEECH_PROVIDER=whisperx SPEECH_REAL_TEST=1 python -m unittest tests.test_speech_real`. Also not verified: GPU operation, non-English speech,
and Story 16 itself (its transcript is made by running the job on the live studio after deploy; nothing was run against
production data).

### Why `small`
Measured on the studio server (CPU, int8) on the same 90 s of film dialogue: `base` 15 s, 0.4 GB, mean word confidence 0.83, and it misheard whole phrases ("Pegasus, what's this here? It's" for "Pegasus wants to see us"; "save her success" for "savor success"). `small` 27 s, 1.0 GB, confidence 0.91, and heard both correctly. The worker's limit is 4 GiB and long films are heard in 10-minute parts, so `small` fits. Set `SPEECH_MODEL=base` to go back.
