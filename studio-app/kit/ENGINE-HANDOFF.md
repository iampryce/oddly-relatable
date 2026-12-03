# Acting engine + character styles: handoff for the Mac session (3 Dec 2026)

Owner rule: every story gets its OWN look and its OWN performance unless he chooses otherwise. Episode 2 is not to be rebuilt; this is engine work only.

## Files (copy into `studio-app/kit/`, overwriting; keep git history, no AI attribution on commits)
- `acting.py` NEW: acting layer on the Blender track (anticipation, squash and stretch, follow-through, breathing, joy hop, exaggeration). `python3 acting.py <track_dir> <out_dir> <profile.json>`.
- `make_heads.py` NEW: head generator. Erases cap and hair from `heads_fl/` and draws a new hairstyle (`messy|spiky|bob|buzz|bald`, rgb). `python3 make_heads.py <out_dir> <style> r,g,b`.
- `draw_exact.py`, `face2.py` CHANGED: env `STYLE=stick|round`, `HEADS` (head sheet dir), `HS` (head scale), `SKIN`, `SHOE`, `TORSO` (body width), `VARIANT` (shirt).
- `build_solo.sh` CHANGED: one-person build for Shorts and landscape; passes those env vars; env `TRK` picks the track dir (use the `acting.py` output).
- `props_art.py` NEW (clutter sprites), `sets.py` CHANGED (`bedroom_evening`), `overlay.py` CHANGED (`--theme clutter`, `--first`, shelf unit).
- `acting_ep2.json`, `ep2_small_achievement.json`: example profile and story.

## Pipeline order for a story
1. director.py (Blender) -> track.json + plan.json
2. acting.py (profile) -> acted track.json (+ plan.json copy)
3. make_heads.py -> head sheet dir (once per character)
4. build_solo.sh / build_format.sh with STYLE, HEADS, HS, TORSO, VARIANT, SKIN, SHOE, TRK=<acted dir>
5. overlay, typed line, logo card, music (unchanged)

## Honest limits (tell the owner, do not hide)
- The acting layer changes the PERFORMANCE of a pose track; it does not invent new actions. Same walk cycle, same set of actions. Truly different walks (waddle, shuffle, bounce), timing/retiming per story, arcs on carries and new secondary gestures are Blender work (new actions in `blender-director-action-library.md`).
- `STYLE=round` and `STYLE=stick` are the only two body styles so far. More styles = more branches in `draw_exact.py`.
- Hands keep held items locked; lag is applied only when nothing is held.
- Not tested: multi-character stories with the acting layer, STYLE=round in the two-person build, other hair styles on all 5 head views (side views of `bob` are rough).
- The squash origin is the maximum foot y over the whole clip; walking up or down steps would need a per-frame ground.

## Dashboard work (also in the spec, section "Acting engine")
1. Story page: Acting panel (ex, anticipation, squash, lag, breath, hop) + character-shape picker (style, hair, head size, body width, colours), before "Make preview".
2. Chat box asks for the story brief (emotion, shape, walk and tempo, signature actions, anticipation, secondary action, exaggeration, ending beat) and shows the filled-in brief for approval.
3. Presets per channel: "Quiet pride", "Nervous", "Heavy and tired", "Bouncy joy".
4. Preview lane renders acting + character style so the owner sees the performance in the 1-min preview.
5. Worker: the new steps (acting, make_heads) go in the `blender-worker`/render path; no GPU or AI call needed.
