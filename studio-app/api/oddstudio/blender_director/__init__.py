"""The Blender director (motion stage): a scripted headless Blender mannequin acts out a story JSON and produces a DRIVING video, a per-frame track
(head, wrists, held object, active tools) and a plan (every grab / release / tool event with its time and slot). An image-to-video model repaints the
driving video as the master character; the kit draws everything else (props, faces, captions, SFX, music, end card).

  engine.py     action registry (@action) + emotions + the story compiler's timeline (pure Python, no bpy)
  director.py   build(story, panel, actor) -> timeline, plan, events (pure Python); the CLI renders frames (needs bpy)
  rig.py        the bpy mannequin and pose engine (needs bpy: only ever imported by the render loop, in the Blender worker)
  pipeline.py   jobs_for(story) -> one run per actor per panel; run_actor() plans or renders one run; encodes the driving video
  job.py        the `blender_director` job (its own queue: oddstudio:jobs:blender, served by `python -m oddstudio.worker --queue blender`)
"""
