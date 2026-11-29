"""Code engine: Explainer Shorts drawn and animated in code (pycairo vector drawing, keyframes, ffmpeg), no AI video
model, $0 per video (owner decision E-1, 2026-11-29). Ported from the owner's code-engine-v1 (anim.py, bgs.py,
render_set.py), split into:

  draw.py      frame geometry constants and drawing primitives (rgb, line, blob, quad, fs, rot)
  timeline.py  Track / Rig keyframes (smoothstep easing)
  props.py     blocks (drawing, grip points)
  rig.py       characters: IK limbs, faces, hair/hats/glasses, clothing styles, blink and walk pose
  sets.py      the set library (workshop, sunset building site, studio, plain)
  layout.py    two stacked panels, labels, end card, one frame
  render.py    frames -> ffmpeg (video) or PNG (still)
  stories/     the stories (Video 1 lives in stories/video1_perfectionist.py, outside the engine code)

Needs pycairo + the cairo library; ffmpeg for video. Imports of cairo happen inside the modules, so importing the
package metadata (STORIES, SETS ids) works without it.
"""
