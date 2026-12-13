# UX standard v2 (proposal, 2026-12-13): not yet approved

v1 (`docs/UX-STANDARD.md`, owner, 2026-12-01) stays as it is and is still the rule until the owner approves this version.
v2 merges v1 with the owner's Flow-style requirements (2026-12-09). The only real conflict was the menu; the rest fits together.

## What was merged

| Topic | v1 said | Flow doc said | v2 |
|---|---|---|---|
| Menu | Home, Library, Archive, Settings | All media, Images, Characters, Scenes, Uploads, Library, Tools, Trash | **Two levels.** The top bar keeps Home, Library, Archive, Settings (v1). Inside one project, a left menu lists that project's parts: Shot list, All media, Images, Clips, Characters, Scenes, Uploads, Archived (Flow). |
| Flow's "Library" | n/a | menu item | The top-bar Library (characters, sets and music shared by all projects). |
| Flow's "Trash" | Archive, nothing deleted | Trash | **Archived** in the project menu. Nothing is deleted (v1 rule 6 wins). |
| Flow's "Tools" | n/a | menu item | Not a menu item. Tools are asked for in the chat. |
| Input | One chat-first input on Home | A chat box drives everything | On Home, the chat box sits in the middle. In a project, it is the chat panel on the right (a bottom bar on a phone). |
| Screen | One thing at a time | No noise, one project at a time | Both. The middle shows one section of one project; the steps are still one at a time. |
| Characters | Inside Library | First-class, made once, locked, auto-attached | A **Characters** section in every project (locked, with voice), drawn from the shared Library. |
| Costs | Price on the button, confirm click | Price shown first, no paid call without a go, test one before a batch | Price on the button, then "Go · $x" in the chat. The first paid call is always a single test. |
| Studios | Switched from the top | n/a | Unchanged: the switcher in the top bar. |

## The rules (v1 rules 1–11 carry over; changes are in bold)

1. Chat-first. **Home: one chat box. Inside a project: the chat panel drives the project (paste, ask, approve).**
2. One thing at a time. **One project, one section in the middle.** Finished steps collapse into a line or chip.
3. Clear status everywhere: one plain status and one main button (Continue).
4. Plain language. Internal terms go in "Details".
5. Costs visible: price on the button, a confirm click, Free says "Free". **No paid call without a go; test one before a batch.**
6. Clean lists. Old items are hidden, never deleted. **Flow's "Trash" is called Archived.**
7. **Menu, two levels:** top bar Home, Library, Archive, Settings; in a project, a left menu of its parts. Studios are switched from the top.
8. Errors say what to do.
9. Same everywhere: the same frame, chat, step cards, status chips and buttons in every studio.
10. Mobile-friendly. **On a phone the project menu becomes a bottom tab bar and the chat a bottom input.**
11. Review before deploy: screenshots go to the owner first.
12. **Characters and style are locked.** Once approved, a character (full body, optional voice) and the style master are attached to every later prompt. Changing them needs an "Unlock to change".
13. **The owner approves the board before clips**, and every clip before export.
