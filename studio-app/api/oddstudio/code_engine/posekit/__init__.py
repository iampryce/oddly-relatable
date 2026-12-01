"""Pose-sheet kit (owner decision 2026-12-01): the explainer render path. A character is a POSE SET (AI-drawn blank-face body poses, one
PNG each) plus a MANIFEST of anchors (cast/<id>/manifest.json). The kit keys the white, draws the v3 face per emotion on the head, switches
poses (hard cuts) with slide, bob and ease, and owns the set and the props (bedroom.py), so a new character = new pose set + manifest.
  keyer.py     white -> transparent, head circle, feet, bbox
  bedroom.py   the kit-drawn v3 bedroom: back and front layers + anchors (data)
  render.py    the timeline -> frames -> video"""
