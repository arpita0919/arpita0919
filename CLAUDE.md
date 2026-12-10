# arpita0919 profile README

GitHub profile repo (`arpita0919/arpita0919`). The README is a Frutiger Aero desktop built
from generated SVGs. **`README.md` and `assets/aero/*.svg` are generated: never hand-edit
them.** Change `profile.config.json` or `scripts/render_assets.py`, then re-render.

## Pipeline

| Step | File | Does |
|---|---|---|
| config | `profile.config.json` | hand-edited copy: repo display names/descriptions/tech/colours/live URLs, bio, skills, activity rules |
| fetch | `scripts/fetch_github.py` | public GitHub API → `data/github.json` (repos, languages, last 10 commits each). Stdlib only. |
| render | `scripts/render_assets.py` | config + data → `assets/aero/*.svg` + `README.md`; deletes stale tile SVGs |
| update | `scripts/update.sh` | clean-tree check → ff-only sync of `main` → venv → fetch → render → commit if changed → push |

Inputs the renderer embeds: `assets/wallpaper.jpg` (cat Bliss wallpaper, 736×460),
`assets/icons/folder_yellow.png` (chenille folder), `assets/icons/shark.png`,
`assets/icons/flipphone.png`. Other files in `assets/icons/` are unused leftovers from the
original element sheets.

### Automated refresh (the normal job)

```bash
scripts/update.sh                 # fetch, render, commit, push to main
NO_PUSH=1 scripts/update.sh       # dry run: commit locally only
NO_FETCH=1 scripts/update.sh      # re-render from committed data/github.json
```

- Needs `python3` (Pillow is installed into a gitignored `.venv/` on first run) and `curl`.
- Optional env: `GITHUB_TOKEN`/`GH_TOKEN` (rate limit only; everything read is public),
  `GIT_AUTHOR_NAME`/`GIT_AUTHOR_EMAIL` (default `arpita0919 <arpita0919@users.noreply.github.com>`).
- Pushing needs a working git credential for github.com (e.g. `gh auth setup-git`).
- It refuses to run with uncommitted tracked changes, syncs `main` fast-forward only, stages
  **only** `README.md`, `assets/aero/`, `data/github.json`, and exits 0 without committing when
  nothing changed. Never force-push; if the ff-only merge fails, stop and report.
- Why no-op runs stay no-op: fetch output has no timestamps and sorted keys; render is
  deterministic (seeded bubbles); the profile repo itself and `exclude_repos` are never
  fetched, so this repo's own pushes can't feed back into the next run.
- Embedded icons come from `assets/icons/derived/<name>-<height>.png`, encoded once and
  committed. Never delete or re-encode them casually: PNG/quantize bytes differ between macOS
  and Linux, and re-encoding makes local and Actions renders flip-flop. A new size is created
  on first use and committed by `update.sh`.
- python.org Pythons on macOS often lack a CA bundle; `fetch_github.py` falls back to `curl`
  automatically on SSL errors.

### Schedule: GitHub Actions

`.github/workflows/refresh-profile.yml` runs `scripts/update.sh` every hour at :17 and on
demand (Actions tab → Refresh profile → Run workflow). It pushes with the built-in
`GITHUB_TOKEN` (`contents: write`); pushes made with that token don't trigger workflows, so
there is no loop. A run with nothing new ends with "profile already up to date" and no commit.
GitHub disables scheduled workflows after 60 days without repository activity; if the profile
goes quiet that long, re-enable it from the Actions tab. Editing a file under
`.github/workflows/` and pushing it requires a token with the `workflow` scope.

### What updates on its own vs. needs a config edit

- **Automatic:** which repos are featured (3 most recently pushed, after `pinned`), the
  activity list, desktop folder labels, live-demo links (repo `homepage`), tiles for brand-new
  repos (name = repo name, desc = GitHub description or "fresh new project", tech = top 2
  languages, colours by primary language).
- **Needs `profile.config.json`:** nicer display names/descriptions/tech for new repos,
  `coursework` membership, `hidden` (repos that get no tile anywhere but can still appear in
  activity; currently iwt_project, FCS and SPC), `exclude_repos` (duplicates/forks you don't want shown), `pinned`,
  bio, skills. Skill bar levels are hand-picked, not measured.
- Hard-coded personal strings live in `render_assets.py`: `arpita0919.exe` titles, the terminal
  `whoami` line, balloon text, footer copy ("thanks for stopping by", "made by arpita ♡").

## Global design rules

- Look: Windows XP Bliss × Vista/7 Aero, playful but tidy. Every section sits on the same
  wallpaper inside a rounded panel (`rx 18`, 1.5px white 70% stroke) so the page reads as one
  desktop on GitHub's dark background.
- **Self-contained SVG only.** GitHub serves `<img>` SVGs sandboxed: no external images/fonts/
  scripts, no links inside images. Embed bitmaps as base64 data URIs; animate with CSS only.
  Anything clickable must be its own `<img>` wrapped in `<a>` in the README.
- Fonts (system stacks, never web fonts): UI `'Segoe UI', 'Helvetica Neue', Helvetica, Arial`;
  mono `Consolas, Menlo, 'Courier New'` (char width assumed 0.6em → 9.6px at 16px, 8.4px at 14px).
- Aero glass window (`aero_window`): drop shadow (blur 11, `#001833` 50%) → frosted copy of
  `#wall` (Gaussian blur 9) clipped to `rx 9` → `#glass` gradient → faint diagonal streaks →
  top gloss → 1px dark outer border + 1px white inner border. Title 15px `#0a2240` with white
  glow, optional 18–20px icon at left. Caption buttons hang from the top-right edge: min 29px,
  max 28px, close 47px (red `#btnRed`, glowing), 20px tall.
- Desktop labels: 13px white with dark drop shadow (`#lbl`). Pills: `glossy_pill`, full-radius,
  white 1.5px stroke, gloss on top half.
- Progress bars: Vista green `#pbGreen`, grow with `scaleX` (transform-box fill-box), shine sweep.
- Bubbles: seeded (`random.Random(seed)`), never over text; pass `avoid` rects for windows/cat.
- Never cover the cat. Wallpaper uses `preserveAspectRatio="xMidYMid slice"`; on the 1280×676
  desktop area the cat sits at about **x 783–1200, y 120–433**; on 840-wide panels at about
  **x 513–787, y 23–228**. Project tiles use `xMinYMid slice` (sky/hill side, no half-cat);
  coursework tiles use `xMinYMax slice` (hill only, nothing behind the text).
- Keep each SVG under ~400 KB (folder PNG is quantised to 48 colours; wallpaper embedded once
  per SVG and reused via `<use href="#wall">` for frost).
- Text must fit its box: the renderer truncates with `…` (`fit()`) and asserts bio/skills limits.

## Desktop banner — `assets/aero/desktop.svg`

viewBox **1280×720**, README width 100%. Wallpaper fills 1280×676; taskbar is the bottom 44px.

| Element | Position / size | Rules |
|---|---|---|
| Terminal `arpita0919.exe` | x40 y36, 640×296; dark client inset 10px (36px from top) | 4 typed lines, 16px mono, pitch 34px, typing via stepped cover rects; then 280×18 green progress bar + "100% · welcome to my desktop ✦", blinking `C:\>` cursor |
| Notepad `about_me.txt` | x40 y350, 430×316; menu bar 22px; page below | `bio` ≤ **10 lines × 38 chars**, 14px mono, pitch 23px; first and last line blue, first bold; blinking caret after last line |
| shark.exe | image 190px tall at (500, 372), label below | bobs 10px, 2.6s |
| Flip phone | image 180px tall at (680, 50), rotated 14° | ring-wiggle every 4.5s |
| Project folders | up to 4 at x = 700 + i·112, y 462, 64px; labels y 548 | featured names (≤14 chars) then "coursework" |
| System icons | right column centred x≈1220: Computer y34, Internet y138, Recycle Bin y236, Web y362 | drawn glossy icons |
| Balloon "best viewed in 800x600" | x1000 y556, 266×108, tail to tray | pops in at 6.5s |
| Taskbar | y676, 44px, frosted dark glass | start orb cx34; task buttons 170×32 at x 72 + i·178; tray 146px wide; clock fixed at **12:00 AM 1/1/2000** (blinks) |

## Project tiles — `project-<slug>.svg`, `course-<slug>.svg`

- Section header: `explorer.svg`, 840×70 Explorer address bar "Computer ▸ arpita0919 ▸ Projects".
- **Featured:** 200×200, README `width="32%"`, 3 in one line (all `<a>` on one line, separated
  by single spaces). Glass card 172×172 at (14,14) `rx 14`; folder 88px at (56,22); name 17px
  bold y132 (≤16 chars); description 11px y150 (≤32); tech pill 20px tall at y158 (≤20 chars),
  colours from config. Slug = lowercased repo name, non-alphanumerics → `-`.
- **Coursework:** 400×110, README `width="48%"`, 2 per line. Card 376×86 at (12,12); folder 66px
  at (30,20); name 17px bold at (116,50) (≤22); "desc · coursework" 12px at y70 (≤30); pill
  top-right.
- Under the tiles: one `<sub>` line of live-demo links plus "all repositories →".

## Activity window — `activity.svg`

840×330 panel; window (22,26) 796×284 titled "Event Viewer ▸ Recent Activity"; white client
776×238. Header row 26px (Date x52, Project x128, Commit x290); up to **6 rows × 34px**,
alternating tint. Date `Mon D` (UTC); coloured dot (project's 2nd colour) + project name 13px
semibold (≤22); commit subject 12.5px mono, as written (≤62). Rules: newest
first, skip `skip_patterns`, merge same-day same-message rows across repos ("iwt_project · SPC"),
each coursework repo at most `coursework_max` times, excluded repos never shown.

## Skills window — `skills.svg`

840×330 panel; window (22,26) 796×284 "Control Panel ▸ Programs ▸ Installed Skills"; white
client 776×238. Grid 2 columns (x 48 and 432) × 3 rows (y 78 + 74·row), max **6 skills**. Each:
46×46 glossy icon `rx 11` with 2–3 char label; text 13px at +60 (≤46 chars); 290×14 track with
green bar at `level` (0–1), staggered grow + shine. Config row: `[abbr, label, colorTop, colorBottom, level]`.

## Footer — `footer.svg`

840×330 panel, whole image links to the GitHub profile. Aero dialog at (40,46) 330×196 with info
orb, "thanks for stopping by :)" and a glowing OK button; cat stays visible on the right; two
blue glossy pills at y272: "✉ reach out · github.com/arpita0919" and "made by arpita ♡". Below
the image: one line of social pills (`social-<slug>.svg`, from `socials` in the config: `slug`,
`badge`, `text`, `url`, `colors`; each pill is its own `<a>` because images can't hold links), then the visitor counter (komarev, colour `1fa9d8`). No sticky note, no context menu,
no multi-colour badge row (all removed at the owner's request).

## Previewing locally

Render the README through GitHub's markdown API and open it over a local server:
`gh api markdown -f mode=gfm -f text="$(cat README.md)"` → wrap in `github-markdown-dark.css`
→ save as `_preview.html` (gitignored) → `python3 -m http.server`. Note the API turns newlines
inside HTML blocks into `<br>`, which is why each tile row is a single line.
