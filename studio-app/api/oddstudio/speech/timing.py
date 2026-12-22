"""Moving a time between the three clocks a clip lives on, in one place so each conversion is tested once.

- source: seconds into the original file. Transcripts and the owner's subtitle lines are kept here, so trimming a clip
  never moves a word.
- clip: seconds from the clip's own start (what a transcription of the clip's sound reports, and what the renderer's
  scenes use).
- final: seconds into the finished video, where the clip begins at `clip_start` (its place in the timeline layout).
"""
from __future__ import annotations


def r(t: float) -> float:
    return round(float(t), 3)


def clip_to_source(t: float, clip_in: float) -> float:
    return r(t + clip_in)


def source_to_clip(t: float, clip_in: float) -> float:
    return r(t - clip_in)


def clip_to_final(t: float, clip_start: float) -> float:
    return r(t + clip_start)


def source_to_final(t: float, clip_in: float, clip_start: float) -> float:
    return clip_to_final(source_to_clip(t, clip_in), clip_start)


def final_to_source(t: float, clip_in: float, clip_start: float) -> float:
    return clip_to_source(t - clip_start, clip_in)


def inside(t: float, clip_in: float, clip_out: float, slack: float = 0.0) -> bool:
    return clip_in - slack <= t <= clip_out + slack
