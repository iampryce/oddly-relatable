# Flow-style dashboard: plan (2026-12-13, plan and mockups only; nothing is built)

Source: the owner's Flow requirements (2026-12-09) and `docs/UX-STANDARD-v2.md` (a proposal; v1 still rules).
The look **wraps** today's From video flow (ChatGPT by copy and paste, pictures in Google Flow or WaveSpeed, clips in the
Grok app). It does not replace it. No provider calls are added in milestones 1–3.

Mockups (all SAMPLE DATA) are in `docs/mockups/`: `fv-*.png` are today's From video screens and `flow-*.png` the proposal.
The harness that makes them is described in `docs/mockups/README.md`.

## Layout

- **Top bar** (as today): brand, studio switcher, Home · Library · Archive · Settings.
- **No project open (Home):** one chat box in the middle ("What do you want to make?"), path chips (Explainer, Voiced Skit ·
  From video, Attach a recording), recent projects below. See `flow-home.png`.
- **One project open:** three columns, see `flow-project-shots.png`.
  - Left: the project menu: Shot list, All media, Images, Clips, Characters, Scenes, Uploads, then Archived.
  - Middle: the chosen section.
  - Right: the chat with the locked chips (characters, style, 9:16) above the input. Pasting ChatGPT's answer happens here.

## Menu

The top-level menu is unchanged. The project menu is new; each item is a filter over the project's things:

| Item | Shows | Exists today? |
|---|---|---|
| Shot list | shot rows, flags, Continue | yes (the From video project page) |
| All media / Images / Clips | the pictures and clips on the shots, as tiles | data yes, view no |
| Characters | locked characters (full body, voice), sets | references page (no lock or voice yet) |
| Scenes | clip order, captions, end card, music, export | no |
| Uploads | the files the owner added | data yes, view no |
| Archived | archived shots, references and pastes | yes, under "Details" |

## Studio switcher

It stays in the top bar (`components/StudioSwitcher.tsx`, `lib/studios.ts`); Cinematic and Kids stay locked. Every studio
uses the same project frame. Only the sections differ (for example, an Explainer has no Characters lock).

## Mobile

- The project menu becomes a bottom tab bar: Shots, Media, Characters, Scenes, More.
- The chat becomes a one-line input above it; tapping it opens the full chat as a bottom sheet (the `bsheet` styles already exist).
- See `flow-project-mobile.png`, `fv-project-mobile.png` and `fv-shot-mobile.png`.

## Screens that change

- `components/Shell.tsx`: unchanged at the top; it gains a slot for the project frame.
- `app/(studio)/page.tsx` (Home): the chips gain "Voiced Skit · From video"; otherwise unchanged.
- `voiced/from-video/[id]/page.tsx`: its steps move into the frame. The paste box moves to the chat; the Shot list keeps its rows.
- `voiced/from-video/[id]/refs`: becomes the Characters section (lock, voice).
- New: the Media, Scenes and Uploads sections.
- Unchanged: the shot card (`shot/[n]`) and the Archive page.

## Components reused

- `components/FromVideo.tsx`: `Crumbs`, `CopyButton`, `FileSlot`, `FlagList`, `RawFlag`, `Text`.
- `components/ui.tsx`: `ErrorBox`, `Empty`.
- `components/CopyFallback.tsx`, `StudioSwitcher.tsx`.
- `lib/fromVideo.ts`: status, time, progress and paste text.
- The CSS classes `home-list` / `home-row`, `ep-status`, `card`, `btn`, `badge`, `drop`, `bsheet`.
- New: `ProjectFrame` (the menu, middle and chat), `ChatPanel`, `Tiles`, `Timeline`. Prototypes of these are in
  `docs/mockups/render/flow/`; they are not in the app.

## Build order (small milestones; each one gets screenshots, then the owner's go)

1. **Frame only.** *(Built 2026-12-13 on local main; screenshots `docs/mockups/m1-*.png` wait for the owner's review.)* Add `ProjectFrame` around the From video project with the Shot list and Archived items. Move the paste box
   into the chat panel. No new data or backend. Add the phone bottom bar.
2. **Media views.** *(Built 2026-12-13 on local main; screenshots `docs/mockups/m2-*.png` wait for the owner's review.)* All media, Images, Clips and Uploads as tiles from the existing shot files. Read-only, no backend.
3. **Characters.** *(Built 2026-12-13 on local main, migration 0028; the style lock is one editable setting; screenshots `docs/mockups/m3-*.png` wait for the owner's review.)* Turn references into characters: a "Locked" flag, a full-body picture and an optional voice file.
   This needs a small migration; the voice is an uploaded file only, with no TTS call.
   **Follow-on (built 2026-12-13 on local main, migration 0029; screenshots `docs/mockups/fo-*.png` wait for the owner's review):**
   acting fields on each shot (collapsed Acting section, each with Copy, all verbatim); the parser skips web-research noise and
   lists it as not used; a Step 1 paste fills Characters (role, headwear, accessories, torso colour, sheet prompt) and keeps the
   who-speaks-and-listens table; a new menu item **Style and rules** keeps the style lock, acting bible, rules, speakers table
   and the studio-wide opening template, word for word with History, and copies the opening message (template, then style lock).
4. **Scenes, local.** Clip order, captions with the current word highlighted, end card, music and per-platform export, all
   rendered on this computer (Free). Export opens only after every clip is approved.
5. **Provider buttons (later, separate go).** Picture and clip generation through the swappable provider layer, with the
   price on the button, a spend guard, one test before a batch, and board approval before clips. This is the first milestone
   with paid calls.

## For the owner to decide

1. Approve `UX-STANDARD-v2.md`, or say what to change. The main point is the two-level menu, with Trash called "Archived".
2. Are the screenshots right? Should milestone 1 start?
3. Should Scenes export locally, or wait for the v6/B-pipeline renderer? (This plan assumes local.)
4. Which voices apply to characters: only the owner's own recordings, or the existing voice library?
