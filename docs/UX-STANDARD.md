# UX standard (owner, 2026-12-01)

The rules every screen of the studio follows: Explainer, Voiced Skit and any later studio (Cinematic, Kids). A new screen is
not done until it passes this list.

1. **Chat-first.** Every studio and flow starts with one input, "What do you want to make?". The idea text or an attached file decides the
   path. No forms up front.
2. **One thing at a time.** Each screen shows only the current step and what is needed now. Finished steps collapse into a one-line
   summary; future steps stay hidden until reached.
3. **Clear status everywhere.** Every item shows one plain status ("Waiting for you: approve the stills", "Rendering... 60%", "Ready to
   post") and one main button: **Continue**.
4. **Plain language.** No internal terms (`code_vector`, job ids, migrations) on screen; they go in a collapsible "Details" area.
5. **Costs visible.** Anything that spends money shows the price on the button and needs a confirm click. Free actions say "Free".
6. **Clean lists.** Home shows only recent active items. Old and empty items are hidden (
   never deleted).
7. **Simple menu.** Home, Library, Archive, Settings. Studios are switched from the top, not with separate menus.
8. **Errors say what to do.** Every error names the problem and the fix, with a button where possible. No dead ends.
9. **Same everywhere.** Studios reuse the same components and layout (input, step cards, status chips, buttons).
10. **Mobile-friendly.** Usable on a phone screen: the owner checks and approves from a phone too.
11. **Review before deploy.** Screenshots of any new or changed screen go to the owner before anything is deployed.

## Home page (first application)

- One chat-style input, "What's your next video about?" with a **Make it** button, and "Attach a recording instead (Remake Audio)".
- Typing an idea creates a new Explainer with the idea filled in and goes straight to its story step; attaching a recording
  starts a Remake Audio episode.
- Below it: the last 6 recent videos with a plain status and a Continue button.
- The narrated-short flow is removed from the UI (routes redirect Home); its data stays in the database. Empty/old items are hidden, never deleted. Menu: Home, Library, Settings. Home has two paths (chips): Explainer, Voiced Skit (input: Remake from video). Names locked in DECISIONS E-20.
- Menu: Home, Library (characters, sets, music), Archive, Settings (Chat lives inside Library or Settings).
