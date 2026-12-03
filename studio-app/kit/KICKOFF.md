# Kit video pipeline: kick-off for the Mac Claude Code session (3 Dec 2026)

Read first (Claude Project "Youtube", docs):
- `claude/ai-youtube-studio/kit-dashboard-integration-spec.md`  (what to build, phases, acceptance)
- `claude/ai-youtube-studio/blender-wan-kit-pipeline-lessons.md` (how the kit works, decisions, lessons)
- `claude/ai-youtube-studio/ai-handoff-latest.md` (repo rules, server, deploy)

This folder is the kit as it exists today (built and verified in the chat workspace).
- Python files: engine, rig, director (Blender headless), draw_exact, draw_master, face2, overlay, sets, tools_art, typing_overlay, logo_card.
- Assets: char_master_flatcap_s72.png, heads/, heads_fl/, profile_archibald_800.png, badge_*.png.
- `video1_v5walk.json` = the Video 1 story. `build_format.sh landscape|shorts` = the whole build (edit its hard-coded paths: /home/claude/kit, /mnt/user-data/outputs/bd, the Atlas mp3 path, and `python3 /home/claude/dir/director.py`).
- `reference/video1_landscape.mp4`, `reference/video1_shorts.mp4` = the accepted output to match (phase 1 acceptance).
- Atlas music file is NOT included (licence unconfirmed): `atlasaudio-inspirational-636499.mp3` from the owner's uploads.
- Fonts: Inter (/usr/share/fonts/opentype/inter/). Python deps: numpy scipy pillow. ffmpeg. Blender for director.py/rig.py (the chat workspace ran bpy headless).

Do phase 1 first: commit the kit under studio-app/kit/, run it in the worker from a story JSON, reproduce the two reference videos. Then phases 2 to 5 of the spec.

Repo rules: push straight to main on one branch; NO AI author or co-author attribution on commits; screenshots before deploy per docs/UX-STANDARD.md; keep legacy data; everything generic and data-driven; show the price and wait for the owner's "go" before any paid call; do not publish; end the session with a wrap-up summary of what was accomplished.
