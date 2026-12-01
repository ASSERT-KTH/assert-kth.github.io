# ASSERT Team Dashboard (prototype)

A green-and-black status board for the ASSERT team at **KTH Royal Institute of
Technology**, Division of Theoretical Computer Science (**TCS**). It is meant to
be shown both on the website (`/dashboard/`) and full-screen on the department
monitor.

## Features

- Live clock in **Stockholm time** (`Europe/Stockholm`), with date.
- One tile per team member, driven by `cells/manifest.json`.
- **Microfrontend cells**: each member owns `cells/<id>/` and fully controls
  what renders inside their tile. Cells load in **sandboxed iframes**
  (`allow-scripts allow-popups`), so a broken or mischievous cell cannot take
  down the board or touch other cells.
- **Monitor mode**: point the department screen at `/dashboard/?monitor=1`.
  The board becomes a rotating kiosk that loops through scenes, 5 minutes each:
  1. splash — team name, Stockholm time, university, department
  2. people — the full roster
  3. one scene per live microfrontend, fullscreen (2 minutes each)
  4. all microfrontends together
  5. open master thesis topics — "Searching for a Master thesis topic?
     Consider:" — per category, first an overview page listing all titles,
     then one page per topic with a short TL;DR. Each page stays up for as
     long as it takes to read it (overview: 20s + 2.5s per title; topic:
     10s + 1s per TL;DR word, 20–45s). A QR code to the full descriptions
     (www.monperrus.net/martin/topics, `topics-qr.svg`) and a contact line
     (monperrus@kth.se) stay on screen throughout. With 44 topics in 3
     categories this scene runs ~28 minutes. Data comes from `topics.json`, a snapshot of
     [ASSERT-KTH/topics](https://github.com/ASSERT-KTH/topics) (current/);
     refresh it anytime with `python3 dashboard/update-topics.py`
     (needs the `gh` CLI authenticated). TL;DRs live in `topic-tldrs.json`,
     keyed by the topic's `.tex` file name; the script lists new topics that
     lack one (the monitor shows the full description, 45s–2min on screen,
     until a TL;DR is added). A scheduled GitHub Action
     (`.github/workflows/update-topics.yml`) runs it daily, commits the
     result when it changed, and triggers a site rebuild — so the monitor
     follows the topics repo without anyone touching the dashboard.

  A thin progress strip at the bottom shows the current scene and what comes
  next. Override the scene length for testing with `&secs=10` (seconds).
- **Christmas mode**: from 1 December to 6 January the board snows, the
  ASSERT wordmark wears a santa hat, and a reindeer gallops along the scene
  progress bar (now a candy-cane stripe). Force it with `?xmas=1`, or turn
  it off with `?xmas=0`.

## How a member adds their cell

1. Write your prompt in `cells/<your-id>/prompt.md` — a natural-language
   description of what your tile should show. This is the source of truth;
   ask Claude (or any LLM) to generate the cell from it, or write it by hand.
2. Put the result in `cells/<your-id>/index.html`. It must be self-contained
   (inline CSS/JS; it runs sandboxed, same-origin assets under your folder are
   fine). Suggested theme tokens, to keep the board coherent:
   ```css
   --bg: #0b120d;  --ink: #d8f5e0;  --ink-2: #8fbf9f;  --ink-3: #55805f;
   --green: #35e07c;  --green-dim: #1f9e57;  --amber: #e0b435;  --line: #1d3323;
   ```
3. Flip your `"cell": false` to `true` in `cells/manifest.json`.
4. Open a PR. Until then, your tile shows *“awaiting prompt”*.

## Running locally

`fetch()` of the manifest needs an HTTP server — `file://` won't work:

```sh
make serve            # Jekyll, then http://localhost:4000/dashboard/
# or, from the repo root:
python3 -m http.server # http://localhost:8000/dashboard/
```

Example cells so far: `sofia` (terminal session), `martin` (quote cycler),
`aman` (build matrix) — each folder shows its `prompt.md` next to the
generated `index.html`.
