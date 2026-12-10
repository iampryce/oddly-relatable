# Lit night sets (code engine)

Status: **built locally, proposed, not approved.** This is a decision-style note, not a DECISIONS.md entry; the register is
unchanged (E-21 stays unwritten until the owner says "approve E-21").

## What it is

A "lit night" option for the code engine's sets. It is registry data plus one reusable module, with no story-specific code:

- `code_engine/lighting.py`: a generic lighting pass.
  - `night_draw(base_draw, spec)` draws the background: the base set, a dark navy grade, a night sky in the window (city or moon), pendant lamps with warm cones and floor pools, and the window's glow and light spill.
  - `light_foreground(...)` lights the panel's foreground (furniture, props, actors). It applies the set's light colour (warm near lamps, cool near the window), a soft rim of each light along the edge facing it, and a fading reflection on the floor.
- `code_engine/sets.py`:
  - `LIT_NIGHT` holds the data: `office_night` and `bedroom_night`, each a base set plus a lighting spec.
  - `lit_variant(id, base, lighting)` registers a lit version of any code set. It keeps the same furniture and floor line, adds the tags `night` and `lit`, and checks the spec. `list_sets()` reports `lit`.
- `code_engine/scene.py`: on a set with `lighting`, `draw_panel` draws the foreground into one group and hands it to `light_foreground`. Every other set takes the old path unchanged.

Palette: our own (navy grade `#2B3566`/`#3B4677`, warm lamp `#FFB45A`, cool window `#7FB2FF`). Nothing is taken from a reference channel.

A story opts in by choosing the set id, e.g. `"set": "office_night"`. There are no new story fields and no new fonts.

## Checks

- `tests/test_lit_sets.py` covers:
  - the registry: base furniture and floor kept, flat sets untouched, bad specs refused, any code set can be lit from data alone;
  - rendering: the wall turns dark navy, the lamp cone is warm, there is a reflection on the floor, and bubbles still work.
- Video 1 is still pixel-identical (`test_video1_pixels`, all 768 frames, CI replica).
- Proof: `studio-work/_scratch/look-study/lit-night/contact-sheet.png` shows Planning vs Execution, flat office vs `office_night`, plus bedroom vs `bedroom_night`.

## Known limits

- There is one rim direction per light per panel, taken from the actors' mean head. A hand far from the head can catch the rim on the wrong side.
- The reflection assumes everything stands on the floor line; something on a table reflects from the floor line too.
- The auto camera can crop a ceiling lamp. That is why the lamps sit to one side, below the label.
- Rendering is slower: each lit panel draws its foreground about four times (group, tint, one rim per light, reflection).
