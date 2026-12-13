# Mockups (SAMPLE DATA, for the owner's review)

Every picture here shows **sample data** (`render/fixtures.mjs`, hand-made) and carries a purple "SAMPLE DATA" banner.
They are not screenshots of the live app, and nothing was deployed.

- `fv-*.png`: the From video screens before milestone 1 (the real page code, rendered with sample data). `*-mobile` is a phone (390 px wide).
- `m1-*.png`: milestone 1 of the plan (built in the app): the From video pages inside the project frame (menu, page, chat),
  with the real layout. Made 2026-12-13 for the owner's review before milestone 2.
- `m2-*.png`: milestone 2: the media views (All media, Images, Clips, Uploads) and the full project menu. Made 2026-12-13
  for the owner's review before milestone 3.
- `m3-*.png`: milestone 3: Characters (style lock, full-body picture, what identifies each character, voice, lock) and the
  shot card with the locks. Made 2026-12-13 for the owner's review before milestone 4.
- `fo-*.png`: the follow-on to milestone 3: Style and rules (filled and empty), the shot card's Acting section (opened, and
  closed as it first shows; a static page cannot be clicked, so `openActing` in `render/pages.mjs` opens it), and Characters
  with the Step 1 texts. Made 2026-12-13 for the owner's review before milestone 4.
- `flow-*.png`: the Flow-style **proposal** (`docs/dashboard-flow-style-plan.md`). Its frame and sections are prototypes in
  `render/flow/`, built from the app's real components and CSS. Prices on them are sample prices.

## How they are made (offline; no Next.js build)

`next build` cannot run in a Linux container on this Mac without downloading swc, so the pages are rendered statically:

1. `render/build.mjs` runs in `node:22-trixie-slim` with `--network none`. It transpiles the real TSX with TypeScript and
   swaps `next/link`, `next/navigation` and `@/lib/hooks` for `render/stubs/` (`useApi` answers from the fixtures). It then
   renders each page in `render/pages.mjs` with `react-dom/server`, with `app/globals.css` and `render/mockup.css` inlined.
2. `render/shoot.sh` screenshots the HTML with headless Chromium in `zenika/alpine-chrome:124` with `--network none`.

Only the first paint is shown: there are no clicks, open menus or effects.
