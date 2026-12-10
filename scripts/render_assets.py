#!/usr/bin/env python3
"""Render the Frutiger Aero profile graphics (assets/aero/*.svg) and README.md.

Inputs:  profile.config.json  (hand-edited: names, copy, colours, bio, skills)
         data/github.json     (written by scripts/fetch_github.py)
         assets/wallpaper.jpg, assets/icons/*.png
Outputs: assets/aero/*.svg, README.md  (both generated: never hand-edit them)

Output is deterministic: same inputs -> byte-identical files (seeded bubbles, no clocks).
Design specs and layout rules live in CLAUDE.md.
"""
import base64, io, json, os, random, re, sys
from datetime import datetime
from PIL import Image

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ data
def _load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


CFG = _load("profile.config.json")
GH = _load(os.path.join("data", "github.json"))
USER = CFG["username"]
LANG_COLORS = {"JavaScript": ["#fff07a", "#d9a400"], "TypeScript": ["#8fd0ff", "#1e6fd0"], "HTML": ["#ffb36b", "#e8650c"],
               "CSS": ["#b9a6ff", "#6a4bd8"], "C": ["#9fb7ff", "#2e4fc9"], "Python": ["#a6f0a0", "#2e9e3b"]}


def fit(s, n):
    """Truncate to n characters with an ellipsis so text never overflows its box."""
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def meta(r):
    o = CFG.get("repos", {}).get(r["name"], {})
    return {"repo": r["name"], "slug": slugify(r["name"]), "name": o.get("name", r["name"]),
            "desc": o.get("desc") or r["description"] or "fresh new project",
            "tech": o.get("tech") or " · ".join(r["languages"][:2]) or r["language"] or "code",
            "colors": o.get("colors") or LANG_COLORS.get(r["language"], ["#8fd0ff", "#1e6fd0"]),
            "url": r["html_url"], "live": o.get("live") or r["homepage"], "pushed": r["pushed_at"]}


_excluded = set(CFG.get("exclude_repos", [])) | {USER}
_repos = [r for r in GH["repos"] if r["name"] not in _excluded]
_course_names = CFG.get("coursework", [])
_hidden = set(CFG.get("hidden", []))  # no tile anywhere, but still allowed in the activity list
COURSE = [meta(r) for n in _course_names for r in _repos if r["name"] == n and n not in _hidden]
_others = sorted((meta(r) for r in _repos if r["name"] not in _course_names and r["name"] not in _hidden),
                 key=lambda m: m["pushed"], reverse=True)
_pinned = [m for n in CFG.get("pinned", []) for m in _others if m["repo"] == n]
FEATURED = (_pinned + [m for m in _others if m not in _pinned])[:CFG.get("featured_count", 3)]
NAMES = {m["repo"]: m["name"] for m in [meta(r) for r in _repos]}
COLORS = {m["repo"]: m["colors"][1] for m in [meta(r) for r in _repos]}


def _activity():
    acfg = CFG.get("activity", {})
    pats = [re.compile(p, re.I) for p in acfg.get("skip_patterns", [])]
    rows = []
    for repo, cs in GH["commits"].items():
        if repo in _excluded:
            continue
        for c in cs:
            if c["message"] and not any(p.search(c["message"]) for p in pats):
                rows.append((c["date"], repo, c["message"]))
    rows.sort(key=lambda x: x[0], reverse=True)
    merged = []
    for date, repo, msg in rows:  # same day + same message in several repos -> one row
        hit = next((m for m in merged if m[0][:10] == date[:10] and m[2].lower() == msg.lower()), None)
        if hit:
            if NAMES[repo] not in hit[1]:
                hit[1].append(NAMES[repo])
        else:
            merged.append([date, [NAMES[repo]], msg, COLORS[repo]])
    # coursework repos (many near-identical "add practical" commits) show at most N times
    cmax, seen, kept = acfg.get("coursework_max", 1), {}, []
    course_names = {NAMES[n] for n in _course_names if n in NAMES}
    for row in merged:
        cw = [n for n in row[1] if n in course_names]
        if cw and len(cw) == len(row[1]) and all(seen.get(n, 0) >= cmax for n in cw):
            continue
        for n in cw:
            seen[n] = seen.get(n, 0) + 1
        kept.append(row)
    out = []
    for date, names, msg, col in kept[:acfg.get("count", 6)]:
        d = datetime.fromisoformat(date.replace("Z", "+00:00"))
        out.append((f"{d:%b} {d.day}", fit(" · ".join(names), 22), fit(msg, 62), col))
    return out


ACTIVITY = _activity()
DESKTOP_FOLDERS = [fit(m["name"], 14) for m in FEATURED] + (["coursework"] if COURSE else [])
assert len(CFG["bio"]) <= 10 and all(len(l) <= 38 for l in CFG["bio"]), "bio: max 10 lines of 38 chars (Notepad window)"
assert len(CFG["skills"]) <= 6 and all(len(s[1]) <= 46 for s in CFG["skills"]), "skills: max 6 rows, 46-char labels"
ICONS = os.path.join(ROOT, "assets", "icons")
OUT = os.path.join(ROOT, "assets", "aero")
os.makedirs(OUT, exist_ok=True)
WRITTEN = set()

UI = "'Segoe UI', 'Helvetica Neue', Helvetica, Arial, sans-serif"
MONO = "Consolas, Menlo, 'Courier New', monospace"
HAND = "'Segoe Print', 'Bradley Hand', 'Comic Sans MS', cursive"


DERIVED = os.path.join(ICONS, "derived")


def data_uri(name, max_h):
    """Embed a resized icon. Each size is encoded once and committed to assets/icons/derived/:
    PNG/quantize bytes differ between macOS and Linux builds, so re-encoding on every run would
    make local and GitHub Actions renders overwrite each other forever."""
    cached = os.path.join(DERIVED, f"{name}-{max_h}.png")
    if not os.path.exists(cached):
        im = Image.open(os.path.join(ICONS, name + ".png"))
        if im.height > max_h:
            im = im.resize((round(im.width * max_h / im.height), max_h), Image.LANCZOS)
        if name.startswith("folder"):
            im = im.convert("RGBA").quantize(48, method=Image.Quantize.FASTOCTREE)
        os.makedirs(DERIVED, exist_ok=True)
        im.save(cached, "PNG", optimize=True)
    with open(cached, "rb") as f:
        raw = f.read()
    size = Image.open(io.BytesIO(raw)).size
    return "data:image/png;base64," + base64.b64encode(raw).decode(), size


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------------------------ shared defs
DEFS = f"""
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#0646b8"/><stop offset=".42" stop-color="#2585ee"/>
  <stop offset=".78" stop-color="#86ccff"/><stop offset="1" stop-color="#d9f2ff"/></linearGradient>
<linearGradient id="hillB" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#a6e651"/><stop offset="1" stop-color="#3b9a1a"/></linearGradient>
<linearGradient id="hillF" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#79d532"/><stop offset=".5" stop-color="#3d9c16"/><stop offset="1" stop-color="#1d6408"/></linearGradient>
<radialGradient id="hillShine" cx=".35" cy=".05" r=".7">
  <stop offset="0" stop-color="#fff" stop-opacity=".5"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<radialGradient id="sun" cx=".5" cy=".5" r=".5">
  <stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset=".25" stop-color="#e9fbff" stop-opacity=".55"/>
  <stop offset="1" stop-color="#bfe9ff" stop-opacity="0"/></radialGradient>
<linearGradient id="aur1" x1="0" y1="1" x2="1" y2="0">
  <stop offset="0" stop-color="#00e5ff" stop-opacity="0"/><stop offset=".35" stop-color="#5ff4ff" stop-opacity=".9"/>
  <stop offset=".6" stop-color="#ffffff" stop-opacity=".95"/><stop offset=".8" stop-color="#9bffcf" stop-opacity=".6"/>
  <stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>
<linearGradient id="aur2" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#ffffff" stop-opacity="0"/><stop offset=".3" stop-color="#ff9bf2" stop-opacity=".55"/>
  <stop offset=".55" stop-color="#9ef7ff" stop-opacity=".9"/><stop offset=".8" stop-color="#fff6a8" stop-opacity=".5"/>
  <stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient>
<radialGradient id="bubble" cx=".5" cy=".5" r=".5">
  <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".72" stop-color="#c8f6ff" stop-opacity=".1"/>
  <stop offset=".93" stop-color="#eafcff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity=".95"/></radialGradient>
<linearGradient id="iris" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#ff8fe8"/><stop offset=".35" stop-color="#8ff4ff"/>
  <stop offset=".7" stop-color="#fff59a"/><stop offset="1" stop-color="#9dffb8"/></linearGradient>
<linearGradient id="glass" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#fff" stop-opacity=".62"/><stop offset=".1" stop-color="#eaf6ff" stop-opacity=".38"/>
  <stop offset=".5" stop-color="#b9e2ff" stop-opacity=".26"/><stop offset="1" stop-color="#ffffff" stop-opacity=".4"/></linearGradient>
<linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#fff" stop-opacity=".75"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="btnBlue" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#f4f9ff"/><stop offset=".45" stop-color="#cfe0f3"/><stop offset=".5" stop-color="#a9c4e2"/><stop offset="1" stop-color="#cde4fb"/></linearGradient>
<linearGradient id="btnRed" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#f8b6a4"/><stop offset=".45" stop-color="#e2654a"/><stop offset=".5" stop-color="#c7351a"/><stop offset="1" stop-color="#f08a52"/></linearGradient>
<linearGradient id="pbGreen" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#d4ffb0"/><stop offset=".45" stop-color="#5fdc3e"/><stop offset=".5" stop-color="#1fae16"/><stop offset="1" stop-color="#6fe64e"/></linearGradient>
<linearGradient id="shine" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".75"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="aquaBack" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#6fe0ff"/><stop offset="1" stop-color="#0d86bf"/></linearGradient>
<linearGradient id="aquaFront" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#d4f8ff" stop-opacity=".96"/><stop offset=".4" stop-color="#5ad3f6" stop-opacity=".92"/>
  <stop offset="1" stop-color="#0c95cc" stop-opacity=".95"/></linearGradient>
<radialGradient id="ocean" cx=".38" cy=".32" r=".75">
  <stop offset="0" stop-color="#b6ecff"/><stop offset=".45" stop-color="#2f8fe6"/><stop offset="1" stop-color="#0a3c96"/></radialGradient>
<linearGradient id="eBlue" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#9fe2ff"/><stop offset=".5" stop-color="#1f7be6"/><stop offset="1" stop-color="#0a3a9a"/></linearGradient>
<linearGradient id="gold" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#fff3a6"/><stop offset=".5" stop-color="#f5b70f"/><stop offset="1" stop-color="#b87300"/></linearGradient>
<linearGradient id="silver" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#ffffff"/><stop offset=".5" stop-color="#d4dbe3"/><stop offset="1" stop-color="#8f9ba8"/></linearGradient>
<linearGradient id="screen" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#5cc6ff"/><stop offset=".65" stop-color="#1572d8"/><stop offset=".66" stop-color="#58c32a"/><stop offset="1" stop-color="#2b8a12"/></linearGradient>
<radialGradient id="orb" cx=".5" cy=".35" r=".65">
  <stop offset="0" stop-color="#c9ffd0"/><stop offset=".45" stop-color="#2fc6a0"/><stop offset="1" stop-color="#065a6e"/></radialGradient>
<linearGradient id="task" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#2b5a8c" stop-opacity=".55"/><stop offset=".5" stop-color="#0f2a4a" stop-opacity=".7"/><stop offset="1" stop-color="#06162b" stop-opacity=".8"/></linearGradient>
<linearGradient id="note" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#fff9c4"/><stop offset="1" stop-color="#ffe46b"/></linearGradient>
<linearGradient id="okBtn" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#eaf6fd"/><stop offset=".45" stop-color="#d9f0fc"/><stop offset=".5" stop-color="#bee6fd"/><stop offset="1" stop-color="#a7d9f5"/></linearGradient>
<filter id="cloud" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="13"/></filter>
<filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="7"/></filter>
<filter id="frost" x="0" y="0" width="100%" height="100%"><feGaussianBlur stdDeviation="9"/></filter>
<filter id="shadow" x="-20%" y="-20%" width="140%" height="160%"><feGaussianBlur stdDeviation="11"/></filter>
<filter id="lbl" x="-20%" y="-40%" width="140%" height="180%"><feDropShadow dx="0" dy="1" stdDeviation="1.4" flood-color="#002" flood-opacity=".9"/></filter>
<filter id="drop" x="-20%" y="-20%" width="150%" height="150%"><feDropShadow dx="3" dy="6" stdDeviation="5" flood-color="#00203f" flood-opacity=".45"/></filter>
<filter id="glow" x="-10%" y="-60%" width="120%" height="220%"><feGaussianBlur stdDeviation="3"/></filter>
"""

BASE_CSS = (".bub{animation:float 7s ease-in-out infinite alternate}"
            "@keyframes float{to{transform:translateY(-28px)}}"
            ".aur{animation:aur 9s ease-in-out infinite alternate}"
            "@keyframes aur{from{opacity:.55}to{opacity:1}}")


def wallpaper(W, H, seed=1, horizon=None):
    """Bliss-style hills under a Vista aurora sky. Returns markup (no wrapper)."""
    rnd = random.Random(seed)
    hz = horizon if horizon is not None else H * .62
    s = [f'<rect width="{W}" height="{H}" fill="url(#sky)"/>',
         f'<circle cx="{W*.16}" cy="{H*.04}" r="{max(W, H)*.42}" fill="url(#sun)"/>']
    # clouds
    for _ in range(max(4, int(W / 160))):
        cx, cy = rnd.uniform(-50, W + 50), rnd.uniform(H * .04, hz - 40)
        sc = rnd.uniform(.6, 1.4) * min(1, H / 500 + .4)
        g = []
        for _ in range(6):
            g.append(f'<ellipse cx="{cx + rnd.uniform(-90, 90)*sc:.0f}" cy="{cy + rnd.uniform(-18, 14)*sc:.0f}" '
                     f'rx="{rnd.uniform(50, 95)*sc:.0f}" ry="{rnd.uniform(18, 34)*sc:.0f}"/>')
        s.append(f'<g fill="#fff" opacity="{rnd.uniform(.75, .95):.2f}" filter="url(#cloud)">{"".join(g)}</g>')
    # hills
    back = f"M0 {hz+18:.0f} C{W*.28:.0f} {hz-46:.0f} {W*.62:.0f} {hz-6:.0f} {W} {hz-34:.0f} L{W} {H} L0 {H}Z"
    front = f"M0 {hz+70:.0f} C{W*.22:.0f} {hz+8:.0f} {W*.5:.0f} {hz-8:.0f} {W*.78:.0f} {hz+40:.0f} S{W*1.02:.0f} {hz+58:.0f} {W} {hz+64:.0f} L{W} {H} L0 {H}Z"
    s += [f'<path d="{back}" fill="url(#hillB)"/>', f'<path d="{back}" fill="url(#hillShine)"/>',
          f'<path d="{front}" fill="url(#hillF)"/>', f'<path d="{front}" fill="url(#hillShine)" opacity=".7"/>']
    # aurora light ribbons
    rib = [
        (f"M{-60} {H*.98:.0f} C{W*.25:.0f} {H*.7:.0f} {W*.45:.0f} {H*.22:.0f} {W*.98:.0f} {-30}", "aur1", 46),
        (f"M{-40} {H*1.05:.0f} C{W*.3:.0f} {H*.8:.0f} {W*.5:.0f} {H*.35:.0f} {W*1.05:.0f} {H*.05:.0f}", "aur2", 26),
        (f"M{W*.62:.0f} {H+20:.0f} C{W*.7:.0f} {H*.55:.0f} {W*.86:.0f} {H*.3:.0f} {W+60:.0f} {H*.18:.0f}", "aur1", 36),
    ]
    for i, (d, grad, wdt) in enumerate(rib):
        s.append(f'<g class="aur" style="animation-delay:-{i*3}s">'
                 f'<path d="{d}" fill="none" stroke="url(#{grad})" stroke-width="{wdt}" filter="url(#soft)" opacity=".75"/>'
                 f'<path d="{d}" fill="none" stroke="url(#{grad})" stroke-width="2.2"/>'
                 f'<path d="{d}" transform="translate(14 -10)" fill="none" stroke="url(#{grad})" stroke-width="1" opacity=".8"/></g>')
    return "".join(s)


with open(os.path.join(ROOT, "assets", "wallpaper.jpg"), "rb") as _f:
    WALL = "data:image/jpeg;base64," + base64.b64encode(_f.read()).decode()


def wallpaper(W, H, seed=1, horizon=None):
    return f'<image href="{WALL}" xlink:href="{WALL}" x="0" y="0" width="{W}" height="{H}" preserveAspectRatio="xMidYMid slice"/>'


_FOLDERS = {}


def bubble(cx, cy, r, dur=7, delay=0):
    return (f'<g class="bub" style="animation-duration:{dur}s;animation-delay:-{delay}s">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#bubble)"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r-.8:.1f}" fill="none" stroke="url(#iris)" stroke-width="{max(1, r*.06):.1f}" opacity=".55"/>'
            f'<ellipse cx="{cx-r*.36:.1f}" cy="{cy-r*.42:.1f}" rx="{r*.34:.1f}" ry="{r*.17:.1f}" fill="#fff" opacity=".85" transform="rotate(-35 {cx-r*.36:.1f} {cy-r*.42:.1f})"/>'
            f'<circle cx="{cx+r*.42:.1f}" cy="{cy+r*.42:.1f}" r="{r*.1:.1f}" fill="#fff" opacity=".6"/></g>')


def bubbles(W, H, n, seed=7, rmin=6, rmax=40, avoid=()):
    rnd = random.Random(seed)
    out = []
    tries = 0
    while len(out) < n and tries < 5000:
        tries += 1
        cx, cy, r = rnd.uniform(10, W - 10), rnd.uniform(10, H - 10), rnd.uniform(rmin, rmax)
        if any(x0 - r < cx < x1 + r and y0 - r < cy < y1 + r for x0, y0, x1, y1 in avoid):
            continue
        out.append(bubble(round(cx), round(cy), round(r, 1), round(rnd.uniform(5, 10), 1), round(rnd.uniform(0, 8), 1)))
    return "".join(out)


def svg(W, H, body, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<style>{BASE_CSS}{css}</style><defs>{DEFS}</defs>{body}</svg>')


def write(name, content):
    if name.startswith("project-"):  # sky/hill side of the wallpaper, no half-cat behind the folder
        content = content.replace('preserveAspectRatio="xMidYMid slice"', 'preserveAspectRatio="xMinYMid slice"')
    elif name.startswith("course-"):  # wide strip: show the hill, keep the cat out from behind the text
        content = content.replace('preserveAspectRatio="xMidYMid slice"', 'preserveAspectRatio="xMinYMax slice"')
    WRITTEN.add(name)
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
        f.write(content)
    print(f"{name:24s} {len(content)//1024:4d} KB")


# ------------------------------------------------------------------ aero glass window
def aero_window(uid, x, y, w, h, title, icon=""):
    s = [f'<rect x="{x+5}" y="{y+12}" width="{w}" height="{h}" rx="10" fill="#001833" opacity=".5" filter="url(#shadow)"/>',
         f'<clipPath id="cp{uid}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9"/></clipPath>',
         f'<g clip-path="url(#cp{uid})"><use href="#wall" xlink:href="#wall" filter="url(#frost)"/>',
         f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="url(#glass)"/>',
         # diagonal glass streaks
         f'<path d="M{x+w*.18} {y} l60 0 l-{h*.9:.0f} {h} l-60 0z" fill="#fff" opacity=".10"/>',
         f'<path d="M{x+w*.18+90} {y} l22 0 l-{h*.9:.0f} {h} l-22 0z" fill="#fff" opacity=".08"/>',
         f'<path d="M{x+w*.72} {y} l40 0 l-{h*.9:.0f} {h} l-40 0z" fill="#fff" opacity=".07"/>',
         f'<rect x="{x}" y="{y}" width="{w}" height="16" fill="url(#gloss)" opacity=".7"/></g>',
         f'<rect x="{x+.5}" y="{y+.5}" width="{w-1}" height="{h-1}" rx="9" fill="none" stroke="#06284d" stroke-opacity=".6"/>',
         f'<rect x="{x+1.5}" y="{y+1.5}" width="{w-3}" height="{h-3}" rx="8" fill="none" stroke="#fff" stroke-opacity=".8"/>']
    tx = x + 14
    if icon:
        s.append(icon)
        tx = x + 38
    s.append(f'<text x="{tx}" y="{y+23}" font-family="{UI}" font-size="15" fill="#fff" stroke="#fff" stroke-width="5" opacity=".75" filter="url(#glow)">{esc(title)}</text>')
    s.append(f'<text x="{tx}" y="{y+23}" font-family="{UI}" font-size="15" fill="#0a2240">{esc(title)}</text>')
    # caption buttons
    bx = x + w - 8 - 104
    by = y + 1
    for i, (bw, kind) in enumerate([(29, "min"), (28, "max"), (47, "close")]):
        gx = bx + [0, 29, 57][i]
        fill = "url(#btnRed)" if kind == "close" else "url(#btnBlue)"
        rl = 5 if i == 0 else 0
        rr = 5 if kind == "close" else 0
        d = (f"M{gx} {by} h{bw} v{19-rr} q0 {rr} -{rr} {rr} h-{bw-rr-rl} q-{rl} 0 -{rl} -{rl} z")
        if kind == "close":
            s.append(f'<path d="{d}" fill="#ff5a2a" opacity=".7" filter="url(#glow)"/>')
        s.append(f'<path d="{d}" fill="{fill}" stroke="#0b2b52" stroke-opacity=".7"/>')
        s.append(f'<rect x="{gx+1}" y="{by+1}" width="{bw-2}" height="8" fill="#fff" opacity=".35"/>')
        cx, cy = gx + bw / 2, by + 10
        if kind == "min":
            s.append(f'<rect x="{cx-5}" y="{cy+2}" width="10" height="3" fill="#fff" stroke="#24476e" stroke-width=".8"/>')
        elif kind == "max":
            s.append(f'<rect x="{cx-5.5}" y="{cy-4.5}" width="11" height="9" fill="none" stroke="#24476e" stroke-width="3"/><rect x="{cx-5.5}" y="{cy-4.5}" width="11" height="9" fill="none" stroke="#fff" stroke-width="1.4"/>')
        else:
            s.append(f'<path d="M{cx-5} {cy-5}L{cx+5} {cy+5}M{cx+5} {cy-5}L{cx-5} {cy+5}" stroke="#5a1406" stroke-width="4.2" stroke-linecap="round"/>'
                     f'<path d="M{cx-5} {cy-5}L{cx+5} {cy+5}M{cx+5} {cy-5}L{cx-5} {cy+5}" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/>')
    return "".join(s)


# ------------------------------------------------------------------ glossy icons
def label(cx, y, text, size=13):
    return f'<text x="{cx}" y="{y}" text-anchor="middle" font-family="{UI}" font-size="{size}" fill="#fff" filter="url(#lbl)">{esc(text)}</text>'


def aqua_folder(x, y, s):
    px = max(32, int(s * 2))
    if px not in _FOLDERS:
        _FOLDERS[px] = data_uri("folder_yellow", px)
    uri, (fw, fh) = _FOLDERS[px]
    h = s * fh / fw
    return f'<image href="{uri}" xlink:href="{uri}" x="{x}" y="{y + (s - h) / 2 + s * .05:.1f}" width="{s}" height="{h:.1f}" filter="url(#drop)"/>'


def _old_aqua_folder(x, y, s):
    return (f'<g filter="url(#drop)">'
            f'<rect x="{x}" y="{y+s*.1}" width="{s*.42}" height="{s*.2}" rx="{s*.06}" fill="url(#aquaBack)" stroke="#0a6f9e" stroke-width="1"/>'
            f'<rect x="{x}" y="{y+s*.18}" width="{s}" height="{s*.66}" rx="{s*.08}" fill="url(#aquaBack)" stroke="#0a6f9e" stroke-width="1"/>'
            f'<rect x="{x+s*.1}" y="{y+s*.12}" width="{s*.74}" height="{s*.5}" rx="2" fill="#fff" transform="rotate(-4 {x+s*.5} {y+s*.4})"/>'
            f'<rect x="{x+s*.16}" y="{y+s*.2}" width="{s*.7}" height="{s*.45}" rx="2" fill="#f2fbff" stroke="#cde9f5"/>'
            f'<path d="M{x+s*.02} {y+s*.36} L{x+s*.98} {y+s*.32} Q{x+s} {y+s*.32} {x+s} {y+s*.36} L{x+s*.96} {y+s*.84} Q{x+s*.95} {y+s*.9} {x+s*.88} {y+s*.9} L{x+s*.12} {y+s*.9} Q{x+s*.05} {y+s*.9} {x+s*.04} {y+s*.84} L{x} {y+s*.4} Q{x} {y+s*.36} {x+s*.02} {y+s*.36}Z" fill="url(#aquaFront)" stroke="#0a7fb0" stroke-width="1"/>'
            f'<path d="M{x+s*.06} {y+s*.4} L{x+s*.94} {y+s*.36} L{x+s*.93} {y+s*.55} Q{x+s*.5} {y+s*.62} {x+s*.07} {y+s*.58}Z" fill="#fff" opacity=".45"/>'
            f'</g>')


CONTINENTS = ["M-.55 -.55 C-.3 -.75 .05 -.7 .1 -.45 C.15 -.25 -.1 -.2 -.2 0 C-.3 .2 -.55 .1 -.6 -.15Z",
              "M.2 -.2 C.45 -.35 .75 -.2 .7 .1 C.65 .35 .45 .3 .35 .55 C.25 .75 .05 .6 .1 .35 C.15 .1 .05 0 .2 -.2Z",
              "M-.4 .35 C-.25 .3 -.15 .45 -.2 .6 C-.25 .75 -.45 .72 -.5 .55Z"]


def globe(cx, cy, r, uid):
    cont = "".join(f'<path d="{d}" transform="translate({cx} {cy}) scale({r})" fill="#4fd23a" stroke="#1d7d16" stroke-width="{1.2/r:.3f}"/>' for d in CONTINENTS)
    return (f'<g filter="url(#drop)"><clipPath id="gl{uid}"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#ocean)"/>'
            f'<g clip-path="url(#gl{uid})">{cont}</g>'
            f'<ellipse cx="{cx-r*.25}" cy="{cy-r*.45}" rx="{r*.55}" ry="{r*.32}" fill="url(#gloss)" opacity=".9"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r-.5}" fill="none" stroke="#08367e" stroke-opacity=".6"/></g>')


def ie_e(x, y, s):
    return (f'<g filter="url(#drop)">'
            f'<ellipse cx="{x+s*.5}" cy="{y+s*.52}" rx="{s*.56}" ry="{s*.24}" fill="none" stroke="url(#gold)" stroke-width="{s*.08}" transform="rotate(-24 {x+s*.5} {y+s*.52})"/>'
            f'<text x="{x+s*.5}" y="{y+s*.86}" text-anchor="middle" font-family="\'Arial Black\', Arial, sans-serif" font-weight="900" font-size="{s*1.05}" fill="url(#eBlue)" stroke="#06307a" stroke-width="1.2">e</text>'
            f'<path d="M{x+s*.86} {y+s*.18} A{s*.56} {s*.24} -24 0 1 {x+s*1.02} {y+s*.36}" fill="none" stroke="url(#gold)" stroke-width="{s*.08}" stroke-linecap="round"/>'
            f'<ellipse cx="{x+s*.42}" cy="{y+s*.34}" rx="{s*.22}" ry="{s*.08}" fill="#fff" opacity=".55"/></g>')


def monitor(x, y, s):
    return (f'<g filter="url(#drop)">'
            f'<rect x="{x}" y="{y}" width="{s}" height="{s*.74}" rx="{s*.08}" fill="url(#silver)" stroke="#6c7886"/>'
            f'<rect x="{x+s*.08}" y="{y+s*.07}" width="{s*.84}" height="{s*.56}" rx="3" fill="url(#screen)" stroke="#3b4a5a"/>'
            f'<ellipse cx="{x+s*.4}" cy="{y+s*.66}" rx="{s*.4}" ry="{s*.12}" fill="#5ccb2c" clip-path="none" opacity="0"/>'
            f'<rect x="{x+s*.08}" y="{y+s*.07}" width="{s*.84}" height="{s*.22}" fill="url(#gloss)" opacity=".7"/>'
            f'<path d="M{x+s*.38} {y+s*.74} h{s*.24} l{s*.06} {s*.14} h-{s*.36}z" fill="url(#silver)" stroke="#6c7886"/>'
            f'<rect x="{x+s*.2}" y="{y+s*.86}" width="{s*.6}" height="{s*.07}" rx="3" fill="url(#silver)" stroke="#6c7886"/></g>')


def recycle_bin(x, y, s):
    return (f'<g filter="url(#drop)">'
            f'<path d="M{x+s*.14} {y+s*.2} L{x+s*.86} {y+s*.2} L{x+s*.76} {y+s*.95} L{x+s*.24} {y+s*.95}Z" fill="#d7f3ff" fill-opacity=".55" stroke="#2f7aa6" stroke-width="1.2"/>'
            + "".join(f'<path d="M{x+s*(.28+i*.11)} {y+s*.27} L{x+s*(.31+i*.095)} {y+s*.9}" stroke="#8cc7e6" stroke-width="2" opacity=".8"/>' for i in range(5)) +
            f'<path d="M{x+s*.4} {y+s*.45} l{s*.1} -{s*.12} l{s*.1} {s*.12} M{x+s*.36} {y+s*.62} l{s*.14} {s*.14} l{s*.14} -{s*.14}" stroke="#25b14a" stroke-width="{s*.07}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<ellipse cx="{x+s*.5}" cy="{y+s*.2}" rx="{s*.38}" ry="{s*.07}" fill="url(#silver)" stroke="#2f7aa6"/>'
            f'<path d="M{x+s*.2} {y+s*.24} L{x+s*.3} {y+s*.9}" stroke="#fff" stroke-width="{s*.06}" opacity=".7" stroke-linecap="round"/></g>')


def info_orb(cx, cy, r):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#eBlue)" stroke="#0b3a8a"/>'
            f'<ellipse cx="{cx}" cy="{cy-r*.45}" rx="{r*.7}" ry="{r*.4}" fill="url(#gloss)"/>'
            f'<text x="{cx}" y="{cy+r*.45}" text-anchor="middle" font-family="Georgia, serif" font-weight="bold" font-style="italic" font-size="{r*1.3}" fill="#fff">i</text>')


def sparkle(cx, cy, r, fill="#fff"):
    return f'<path d="M{cx} {cy-r} Q{cx+r*.15} {cy-r*.15} {cx+r} {cy} Q{cx+r*.15} {cy+r*.15} {cx} {cy+r} Q{cx-r*.15} {cy+r*.15} {cx-r} {cy} Q{cx-r*.15} {cy-r*.15} {cx} {cy-r}Z" fill="{fill}"/>'


def glossy_pill(x, y, w, h, text, c1, c2, fs=13):
    uid = f"p{x}{y}"
    return (f'<linearGradient id="{uid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
            f'<g filter="url(#drop)"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="url(#{uid})" stroke="#fff" stroke-opacity=".9" stroke-width="1.5"/>'
            f'<rect x="{x+4}" y="{y+2}" width="{w-8}" height="{h*.45}" rx="{h*.22}" fill="url(#gloss)"/>'
            f'<text x="{x+w/2}" y="{y+h/2+fs*.36}" text-anchor="middle" font-family="{UI}" font-size="{fs}" font-weight="600" fill="#fff" filter="url(#lbl)">{esc(text)}</text></g>')


def panel(W, H, seed, inner, horizon=None, nbub=10, avoid=()):
    """A rounded wallpaper card: the shared backdrop for every section below the desktop."""
    return svg(W, H,
               f'<clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
               f'<g clip-path="url(#card)"><g id="wall">{wallpaper(W, H, seed, horizon)}</g>'
               f'{bubbles(W, H, nbub, seed + 3, 5, 26, avoid)}{inner}</g>'
               f'<rect x=".75" y=".75" width="{W-1.5}" height="{H-1.5}" rx="17.5" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="1.5"/>',
               CSS_PANEL)


CSS_PANEL = (".pb{transform-box:fill-box;transform-origin:left center;animation:grow 1.6s cubic-bezier(.3,.8,.3,1) both}"
             "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
             ".sh{animation:sweep 2.6s linear infinite}@keyframes sweep{from{transform:translateX(-120px)}to{transform:translateX(420px)}}")


# ================================================================== 1. DESKTOP SCENE
W, H = 1280, 720
TB = 44
shark, (shw, shh) = data_uri("shark", 190)
phone, (phw, phh) = data_uri("flipphone", 180)
shark_s, _ = data_uri("shark", 44)

body = [f'<g id="wall">{wallpaper(W, H - TB, 3)}<rect y="{H-TB}" width="{W}" height="{TB}" fill="#1d6408"/></g>']
css = [CSS_PANEL]

# background bubbles (behind windows)
body.append(bubbles(W, H - TB, 16, 11, 6, 46, avoid=[(40, 30, 690, 340), (40, 345, 480, 670), (1170, 20, 1280, 430), (783, 110, 1200, 440), (690, 450, 1120, 560)]))

# desktop icons — left: projects; right: system
icons = []
for i, name in enumerate(DESKTOP_FOLDERS[:4]):
    ix = 700 + i * 112
    icons.append(aqua_folder(ix, 462, 64) + label(ix + 32, 548, name))
icons.append(monitor(1188, 34, 64) + label(1220, 112, "Computer"))
icons.append(ie_e(1192, 138, 56) + label(1220, 214, "Internet"))
icons.append(recycle_bin(1190, 236, 60) + label(1220, 312, "Recycle Bin"))
icons.append(globe(1220, 362, 26, "a") + label(1220, 408, "Web"))
body += icons

# ---- terminal window
TX, TY, TW, TH = 40, 36, 640, 296
term_icon = (f'<rect x="{TX+12}" y="{TY+8}" width="20" height="16" rx="2" fill="#0b1626" stroke="#7fb3e6"/>'
             f'<text x="{TX+15}" y="{TY+20}" font-family="{MONO}" font-size="9" font-weight="bold" fill="#5dff8a">&gt;_</text>')
body.append(aero_window("t", TX, TY, TW, TH, "arpita0919.exe", term_icon))
cx0, cy0, cw, ch = TX + 10, TY + 36, TW - 20, TH - 46
body.append(f'<rect x="{cx0}" y="{cy0}" width="{cw}" height="{ch}" rx="4" fill="#07101d" stroke="#021" stroke-opacity=".8"/>')
body.append(f'<clipPath id="term"><rect x="{cx0}" y="{cy0}" width="{cw}" height="{ch}" rx="4"/></clipPath><g clip-path="url(#term)">')
lines = [("C:\\&gt; ", "hello world :)", "#7dff9c"),
         ("C:\\&gt; ", "whoami", "#7dff9c"),
         ("", "arpita0919 // student &amp; developer-in-progress", "#7fe3ff"),
         ("C:\\&gt; ", "loading personality.exe ...", "#7dff9c")]
CHW = 9.6
t = 0.5
for i, (prompt, txt, color) in enumerate(lines):
    y = cy0 + 38 + i * 34
    n = len(txt.replace("&amp;", "&"))
    pw = len(prompt.replace("&gt;", ">")) * CHW
    dur = max(.4, n * .05)
    body.append(f'<text x="{cx0+20}" y="{y}" font-family="{MONO}" font-size="16" fill="{color}" xml:space="preserve"><tspan fill="#9fb3c8">{prompt}</tspan>{txt}</text>')
    body.append(f'<rect class="c{i}" x="{cx0+20+pw}" y="{y-17}" width="{cw-20-pw}" height="24" fill="#07101d"/>')
    css.append(f'.c{i}{{animation:t{i} {dur:.2f}s steps({n}) {t:.2f}s forwards}}@keyframes t{i}{{to{{transform:translateX({n*CHW:.1f}px)}}}}')
    t += dur + .3
# Vista progress bar
py = cy0 + 38 + 4 * 34 - 14
body.append(f'<rect x="{cx0+20}" y="{py}" width="280" height="18" rx="3" fill="#1a2737" stroke="#5f7894"/>')
body.append(f'<clipPath id="pbc"><rect x="{cx0+21}" y="{py+1}" width="278" height="16" rx="2"/></clipPath><g clip-path="url(#pbc)">'
            f'<rect class="pb" style="animation-delay:{t:.2f}s;animation-duration:2.2s" x="{cx0+21}" y="{py+1}" width="278" height="16" fill="url(#pbGreen)"/>'
            f'<rect class="sh" x="{cx0+21}" y="{py+1}" width="90" height="16" fill="url(#shine)" style="animation-delay:{t+2.2:.2f}s;opacity:.8"/></g>')
t += 2.3
body.append(f'<text class="fadein" x="{cx0+316}" y="{py+14}" font-family="{MONO}" font-size="16" fill="#7fe3ff" style="animation-delay:{t:.2f}s">100% · welcome to my desktop ✦</text>')
t += .5
body.append(f'<text class="blink" x="{cx0+20}" y="{cy0+38+5*34}" font-family="{MONO}" font-size="16" fill="#9fb3c8" style="animation-delay:{t:.2f}s,{t:.2f}s">C:\\&gt; <tspan fill="#7dff9c">█</tspan></text>')
body.append('</g>')
body.append(f'<rect x="{cx0}" y="{cy0}" width="{cw}" height="{ch*.4:.0f}" rx="4" fill="url(#gloss)" opacity=".12"/>')
css.append(".fadein{opacity:0;animation:fade .5s ease both}@keyframes fade{to{opacity:1}}"
           ".blink{opacity:0;animation:fade 0s both,bl 1.1s steps(1) infinite}@keyframes bl{50%{opacity:0}}")

# ---- notepad window
NX, NY, NW, NH = 40, 350, 430, 316
np_icon = (f'<rect x="{NX+14}" y="{NY+7}" width="16" height="19" rx="2" fill="#fff" stroke="#4a7fb5"/>'
           + "".join(f'<rect x="{NX+17}" y="{NY+12+k*4}" width="10" height="1.5" fill="#6aa0d6"/>' for k in range(3)))
body.append(aero_window("n", NX, NY, NW, NH, "about_me.txt - Notepad", np_icon))
body.append(f'<rect x="{NX+8}" y="{NY+34}" width="{NW-16}" height="22" fill="#f4f8fc" stroke="#a9bdd3"/>')
body.append(f'<text x="{NX+16}" y="{NY+50}" font-family="{UI}" font-size="13" fill="#1b2a3a" xml:space="preserve">File    Edit    Format    View    Help</text>')
body.append(f'<rect x="{NX+8}" y="{NY+56}" width="{NW-16}" height="{NH-64}" fill="#fff" stroke="#a9bdd3"/>')
body.append(f'<rect x="{NX+NW-26}" y="{NY+57}" width="17" height="{NH-66}" fill="#eef3f8"/><rect x="{NX+NW-24}" y="{NY+60}" width="13" height="70" rx="3" fill="url(#btnBlue)" stroke="#8aa6c4"/>')
bio = CFG["bio"]
for i, ln in enumerate(bio):
    weight = ' font-weight="bold"' if i == 0 else ""
    color = "#0b62c4" if i in (0, len(bio) - 1) else "#18222c"
    body.append(f'<text x="{NX+22}" y="{NY+84+i*23}" font-family="{MONO}" font-size="14"{weight} fill="{color}" xml:space="preserve">{esc(ln)}</text>')
body.append(f'<rect class="caret" x="{NX+22+len(bio[-1])*8.4:.0f}" y="{NY+84+(len(bio)-1)*23-14}" width="1.6" height="17" fill="#111"/>')
css.append(".caret{animation:bl 1.1s steps(1) infinite}")

# ---- shark mascot (layered over the terminal edge)
sx, sy = 500, 372
body.append(f'<g class="bob"><image href="{shark}" xlink:href="{shark}" x="{sx}" y="{sy}" width="{shw}" height="{shh}" filter="url(#drop)"/></g>')
body.append(label(sx + shw / 2, sy + shh + 12, "shark.exe", 14))
css.append(".bob{animation:bob 2.6s ease-in-out infinite}@keyframes bob{50%{transform:translateY(-10px)}}")

# ---- flip phone peeking from behind the notepad corner
px_, py_ = 680, 50
body.append(f'<g class="ring"><image href="{phone}" xlink:href="{phone}" x="{px_}" y="{py_}" width="{phw}" height="{phh}" filter="url(#drop)" transform="rotate(14 {px_+phw/2} {py_+phh/2})"/></g>')
css.append(f".ring{{transform-box:view-box;transform-origin:{px_+phw/2:.0f}px {py_+phh/2:.0f}px;animation:ring 4.5s ease-in-out infinite}}"
           "@keyframes ring{0%,78%,100%{transform:rotate(0)}81%{transform:rotate(-7deg)}84%{transform:rotate(7deg)}87%{transform:rotate(-7deg)}90%{transform:rotate(7deg)}93%{transform:rotate(0)}}")

# ---- foreground bubbles
body.append(bubbles(W, H - TB, 7, 23, 8, 30, avoid=[(40, 30, 690, 340), (40, 345, 480, 670), (783, 110, 1200, 440), (690, 450, 1120, 560), (990, 550, 1280, 680)]))

# ---- balloon notification
BX, BY, BW, BH = 1000, 556, 266, 108
body.append(f'<g class="balloon">'
            f'<path d="M{BX+8} {BY} h{BW-16} q8 0 8 8 v{BH-16} q0 8 -8 8 h-30 l10 16 l-28 -16 h-{BW-62} q-8 0 -8 -8 v-{BH-16} q0 -8 8 -8z" fill="#001833" opacity=".35" filter="url(#shadow)" transform="translate(3 6)"/>'
            f'<linearGradient id="bal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#e2eefb"/></linearGradient>'
            f'<path d="M{BX+8} {BY} h{BW-16} q8 0 8 8 v{BH-16} q0 8 -8 8 h-30 l10 16 l-28 -16 h-{BW-62} q-8 0 -8 -8 v-{BH-16} q0 -8 8 -8z" fill="url(#bal)" stroke="#5f84ad"/>'
            + info_orb(BX + 22, BY + 22, 11) +
            f'<text x="{BX+40}" y="{BY+27}" font-family="{UI}" font-size="14" font-weight="bold" fill="#0b3d75">best viewed in 800x600</text>'
            f'<text x="{BX+16}" y="{BY+52}" font-family="{UI}" font-size="13" fill="#1d2b3a">welcome to arpita\'s desktop!</text>'
            f'<text x="{BX+16}" y="{BY+70}" font-family="{UI}" font-size="13" fill="#1d2b3a">grab a bubble &amp; stay a while ✦</text>'
            f'<text x="{BX+16}" y="{BY+92}" font-family="{UI}" font-size="12" fill="#2a6fc0" text-decoration="underline">click here to meet shark.exe</text>'
            f'<image href="{shark_s}" xlink:href="{shark_s}" x="{BX+BW-50}" y="{BY+46}" width="34" height="44"/>'
            f'<path d="M{BX+BW-22} {BY+12} l8 8 m0 -8 l-8 8" stroke="#6b7f95" stroke-width="1.6"/></g>')
css.append(".balloon{opacity:0;transform-box:view-box;transform-origin:1240px 680px;animation:pop .7s cubic-bezier(.2,.9,.3,1.25) 6.5s both}"
           "@keyframes pop{from{opacity:0;transform:translateY(18px) scale(.92)}to{opacity:1;transform:none}}")

# ---- taskbar
ty = H - TB
body.append(f'<clipPath id="tbc"><rect y="{ty}" width="{W}" height="{TB}"/></clipPath>'
            f'<g clip-path="url(#tbc)"><use href="#wall" xlink:href="#wall" filter="url(#frost)"/></g>'
            f'<rect y="{ty}" width="{W}" height="{TB}" fill="url(#task)"/>'
            f'<rect y="{ty}" width="{W}" height="{TB/2}" fill="url(#gloss)" opacity=".18"/>'
            f'<line x1="0" y1="{ty+.5}" x2="{W}" y2="{ty+.5}" stroke="#fff" stroke-opacity=".55"/>')
# start orb
body.append(f'<circle cx="34" cy="{ty+22}" r="25" fill="#7ff" opacity=".35" filter="url(#glow)"/>'
            f'<circle cx="34" cy="{ty+22}" r="21" fill="url(#orb)" stroke="#033" stroke-opacity=".6"/>'
            f'<ellipse cx="34" cy="{ty+12}" rx="15" ry="8" fill="url(#gloss)"/>' + sparkle(34, ty + 23, 10))
for i, (name, icon_fill) in enumerate([("arpita0919.exe", "#0b1626"), ("about_me.txt", "#fff"), ("shark.exe", "#4f86c6")]):
    bx = 72 + i * 178
    active = i == 0
    body.append(f'<rect x="{bx}" y="{ty+6}" width="170" height="32" rx="4" fill="#fff" fill-opacity="{.28 if active else .12}" stroke="#fff" stroke-opacity="{.7 if active else .35}"/>'
                f'<rect x="{bx+1}" y="{ty+7}" width="168" height="13" rx="3" fill="url(#gloss)" opacity=".35"/>'
                f'<rect x="{bx+10}" y="{ty+14}" width="16" height="16" rx="3" fill="{icon_fill}" stroke="#9cc6ef"/>'
                f'<text x="{bx+34}" y="{ty+27}" font-family="{UI}" font-size="13" fill="#fff" filter="url(#lbl)">{name}</text>')
# tray + Y2K clock
body.append(f'<rect x="{W-178}" y="{ty+6}" width="146" height="32" rx="4" fill="#000" fill-opacity=".18" stroke="#fff" stroke-opacity=".2"/>'
            f'<path d="M{W-166} {ty+19} h4 l5 -5 v16 l-5 -5 h-4z" fill="#dff"/>'
            + "".join(f'<rect x="{W-148+k*4}" y="{ty+28-k*3}" width="3" height="{3+k*3}" fill="#dff"/>' for k in range(4)) +
            f'<text class="y2k" x="{W-80}" y="{ty+19}" text-anchor="middle" font-family="{UI}" font-size="12" fill="#fff">12:00 AM</text>'
            f'<text x="{W-80}" y="{ty+34}" text-anchor="middle" font-family="{UI}" font-size="11" fill="#cfe8ff">1/1/2000</text>'
            f'<rect x="{W-22}" y="{ty}" width="22" height="{TB}" fill="#fff" fill-opacity=".12" stroke="#fff" stroke-opacity=".3"/>')
css.append(".y2k{animation:bl 1.6s steps(1) infinite}")

write("desktop.svg", svg(W, H, "".join(body), "".join(css)))

# ================================================================== 2. EXPLORER BAR
W, H = 840, 70
inner = (f'<rect x="10" y="12" width="820" height="46" rx="10" fill="#fff" fill-opacity=".28" stroke="#fff" stroke-opacity=".8"/>'
         f'<rect x="11" y="13" width="818" height="18" rx="9" fill="url(#gloss)" opacity=".6"/>')
for i, (cx, arrow) in enumerate([(38, "M-4 0 l6 -6 M-4 0 l6 6 M-4 0 h10"), (72, "M4 0 l-6 -6 M4 0 l-6 6 M4 0 h-10")]):
    inner += (f'<circle cx="{cx}" cy="35" r="14" fill="url(#eBlue)" stroke="#0b3a8a" opacity="{1 if i == 0 else .65}"/>'
              f'<ellipse cx="{cx}" cy="28" rx="10" ry="6" fill="url(#gloss)"/>'
              f'<path d="{arrow}" transform="translate({cx} 35)" stroke="#fff" stroke-width="2.6" fill="none" stroke-linecap="round"/>')
inner += (f'<rect x="96" y="22" width="520" height="26" rx="4" fill="#fff" stroke="#7c9cbf"/>'
          + aqua_folder(104, 25, 20) +
          f'<text x="132" y="40" font-family="{UI}" font-size="14" fill="#1b2a3a">Computer  ▸  arpita0919  ▸  <tspan font-weight="bold">Projects</tspan></text>'
          f'<rect x="628" y="22" width="190" height="26" rx="4" fill="#fff" fill-opacity=".9" stroke="#7c9cbf"/>'
          f'<text x="640" y="40" font-family="{UI}" font-size="13" font-style="italic" fill="#7a8a9a">Search Projects</text>'
          f'<circle cx="797" cy="33" r="6" fill="none" stroke="#3a6ea5" stroke-width="2"/><path d="M801 37 l6 6" stroke="#3a6ea5" stroke-width="2.6" stroke-linecap="round"/>')
write("explorer.svg", panel(W, H, 21, inner, horizon=H * .9, nbub=0))

# ================================================================== 3. PROJECT TILES
def pill_w(text, fs):
    return round(len(text) * fs * .62 + 26)


W, H = 200, 200
for i, m in enumerate(FEATURED):
    slug, name, desc, tech, (c1, c2) = m["slug"], fit(m["name"], 16), fit(m["desc"], 32), fit(m["tech"], 20), m["colors"]
    pw = pill_w(tech, 11)
    inner = (f'<rect x="14" y="14" width="172" height="172" rx="14" fill="#fff" fill-opacity=".3" stroke="#fff" stroke-opacity=".85" stroke-width="1.5"/>'
             f'<rect x="15" y="15" width="170" height="40" rx="13" fill="url(#gloss)" opacity=".55"/>'
             + aqua_folder(56, 22, 88) +
             f'<text x="100" y="132" text-anchor="middle" font-family="{UI}" font-size="17" font-weight="bold" fill="#fff" filter="url(#lbl)">{esc(name)}</text>'
             f'<text x="100" y="150" text-anchor="middle" font-family="{UI}" font-size="11" fill="#fff" filter="url(#lbl)">{esc(desc)}</text>'
             + glossy_pill(round(100 - pw / 2), 158, pw, 20, tech, c1, c2, 11))
    write(f"project-{slug}.svg", panel(W, H, 40 + i * 3, inner, nbub=4, avoid=[(14, 14, 186, 186)]))

W, H = 400, 110
for i, m in enumerate(COURSE):
    slug, name, desc, tech, (c1, c2) = m["slug"], fit(m["name"], 22), fit(m["desc"], 30), fit(m["tech"], 20), m["colors"]
    pw = pill_w(tech, 11)
    inner = (f'<rect x="12" y="12" width="376" height="86" rx="14" fill="#fff" fill-opacity=".3" stroke="#fff" stroke-opacity=".85" stroke-width="1.5"/>'
             f'<rect x="13" y="13" width="374" height="26" rx="13" fill="url(#gloss)" opacity=".5"/>'
             + aqua_folder(30, 20, 66) +
             f'<text x="116" y="50" font-family="{UI}" font-size="17" font-weight="bold" fill="#fff" filter="url(#lbl)">{esc(name)}</text>'
             f'<text x="116" y="70" font-family="{UI}" font-size="12" fill="#fff" filter="url(#lbl)">{esc(desc)} · coursework</text>'
             + glossy_pill(370 - pw, 24, pw, 20, tech, c1, c2, 11))
    write(f"course-{slug}.svg", panel(W, H, 60 + i * 5, inner, nbub=3, avoid=[(12, 12, 388, 98)]))

# ================================================================== 4. INSTALLED SKILLS
W, H = 840, 330
SK = CFG["skills"]
cp_icon = (f'<rect x="34" y="34" width="20" height="16" rx="3" fill="url(#eBlue)" stroke="#0b3a8a"/><rect x="38" y="38" width="12" height="2" fill="#fff"/><rect x="38" y="43" width="8" height="2" fill="#fff"/>')
inner = [aero_window("s", 22, 26, 796, 284, "Control Panel ▸ Programs ▸ Installed Skills", cp_icon),
         f'<rect x="32" y="62" width="776" height="238" rx="4" fill="#fff" fill-opacity=".86" stroke="#9fb6cf"/>']
for i, (abbr, desc, c1, c2, lvl) in enumerate(SK):
    col, row = i % 2, i // 2
    x = 48 + col * 384
    y = 78 + row * 74
    uid = f"sk{i}"
    inner.append(f'<linearGradient id="{uid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
                 f'<g filter="url(#drop)"><rect x="{x}" y="{y}" width="46" height="46" rx="11" fill="url(#{uid})" stroke="#fff" stroke-width="1.5"/>'
                 f'<rect x="{x+3}" y="{y+2}" width="40" height="20" rx="9" fill="url(#gloss)"/></g>'
                 f'<text x="{x+23}" y="{y+30}" text-anchor="middle" font-family="{UI}" font-size="{15 if len(abbr) < 3 else 13}" font-weight="bold" fill="#fff" filter="url(#lbl)">{esc(abbr)}</text>'
                 f'<text x="{x+60}" y="{y+16}" font-family="{UI}" font-size="13" fill="#15283d">{esc(desc)}</text>'
                 f'<rect x="{x+60}" y="{y+26}" width="290" height="14" rx="3" fill="#e9eef3" stroke="#9aaabb"/>'
                 f'<clipPath id="c{uid}"><rect x="{x+61}" y="{y+27}" width="288" height="12" rx="2"/></clipPath><g clip-path="url(#c{uid})">'
                 f'<rect class="pb" style="animation-delay:{.4+i*.25:.2f}s" x="{x+61}" y="{y+27}" width="{288*lvl:.0f}" height="12" fill="url(#pbGreen)"/>'
                 f'<rect class="sh" x="{x+61}" y="{y+27}" width="70" height="12" fill="url(#shine)" style="animation-delay:{2+i*.3:.1f}s"/></g>')
write("skills.svg", panel(W, H, 52, "".join(inner), nbub=8, avoid=[(22, 26, 818, 310)]))

# ================================================================== 4b. RECENT ACTIVITY (snapshot of latest commits)
W, H = 840, 330
ACT = ACTIVITY
ev_icon = (f'<circle cx="44" cy="42" r="9" fill="url(#eBlue)" stroke="#0b3a8a"/><path d="M44 36 v6 l4 3" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/>')
inner = [aero_window("a", 22, 26, 796, 284, "Event Viewer ▸ Recent Activity", ev_icon),
         f'<rect x="32" y="62" width="776" height="238" rx="4" fill="#fff" fill-opacity=".86" stroke="#9fb6cf"/>',
         f'<rect x="33" y="63" width="774" height="26" fill="url(#btnBlue)" opacity=".8"/>',
         f'<text x="52" y="81" font-family="{UI}" font-size="12.5" fill="#1d3550" font-weight="600">Date</text>'
         f'<text x="128" y="81" font-family="{UI}" font-size="12.5" fill="#1d3550" font-weight="600">Project</text>'
         f'<text x="290" y="81" font-family="{UI}" font-size="12.5" fill="#1d3550" font-weight="600">Commit</text>']
for i, (date, repo, msg, col) in enumerate(ACT):
    y = 92 + i * 34
    if i % 2:
        inner.append(f'<rect x="33" y="{y}" width="774" height="34" fill="#e8f2fc" opacity=".8"/>')
    inner.append(f'<circle cx="{40}" cy="{y+17}" r="0" fill="none"/>'
                 f'<text x="52" y="{y+22}" font-family="{UI}" font-size="13" fill="#4a5d72">{date}</text>'
                 f'<circle cx="{134}" cy="{y+17}" r="5.5" fill="{col}" stroke="#fff" stroke-width="1.5"/>'
                 f'<text x="146" y="{y+22}" font-family="{UI}" font-size="13" font-weight="600" fill="#15283d">{esc(repo)}</text>'
                 f'<text x="290" y="{y+22}" font-family="{MONO}" font-size="12.5" fill="#15283d">{esc(msg)}</text>')
write("activity.svg", panel(W, H, 58, "".join(inner), nbub=8, avoid=[(22, 26, 818, 310)]))

# ================================================================== 5. FOOTER
W, H = 840, 330
DX = 40
inner = [aero_window("d", DX, 46, 330, 196, "arpita0919.exe"),
         f'<rect x="{DX+10}" y="80" width="310" height="152" rx="3" fill="#fff" fill-opacity=".92" stroke="#a9bdd3"/>'
         + info_orb(DX + 44, 116, 18) +
         f'<text x="{DX+76}" y="112" font-family="{UI}" font-size="15" fill="#0b3d75" font-weight="600">thanks for stopping by :)</text>'
         f'<text x="{DX+76}" y="134" font-family="{UI}" font-size="13" fill="#1d2b3a">come back soon —</text>'
         f'<text x="{DX+76}" y="152" font-family="{UI}" font-size="13" fill="#1d2b3a">the shark will miss you.</text>'
         f'<rect x="{DX+206}" y="190" width="96" height="28" rx="4" fill="#3fb4ff" opacity=".6" filter="url(#glow)"/>'
         f'<rect x="{DX+206}" y="190" width="96" height="28" rx="4" fill="url(#okBtn)" stroke="#3c7fb1"/>'
         f'<rect x="{DX+207}" y="191" width="94" height="12" rx="3" fill="#fff" opacity=".6"/>'
         f'<text x="{DX+254}" y="209" text-anchor="middle" font-family="{UI}" font-size="14" fill="#10243a">OK</text>']
badges = [("✉  reach out · github.com/arpita0919", 300), ("made by arpita ♡", 170)]
bx = (W - sum(b[1] for b in badges) - 16) / 2
for text, bw in badges:
    inner.append(glossy_pill(round(bx), 272, bw, 32, text, "#7fd0ff", "#1b6fd6", 13.5))
    bx += bw + 16
write("footer.svg", panel(W, H, 64, "".join(inner), nbub=6,
                          avoid=[(30, 40, 380, 250), (500, 15, 800, 240), (150, 262, 690, 310)]))



# ================================================================== SOCIAL PILLS
# One small transparent SVG per link: an image can't hold links, so each pill is its own <a>.
def social_pill(sc):
    fs, h, badge = 14, 34, sc.get("badge", "")
    bw = 24 if badge else 0
    tw = round(len(sc["text"]) * fs * .6)
    w = 24 + bw + (10 if badge else 0) + tw
    x = y = 4
    c1, c2 = sc.get("colors", ["#7fd0ff", "#1b6fd6"])
    uid = "s" + slugify(sc["slug"])
    body = (f'<linearGradient id="{uid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
            f'<g filter="url(#drop)"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="url(#{uid})" stroke="#fff" stroke-opacity=".9" stroke-width="1.5"/>'
            f'<rect x="{x+4}" y="{y+2}" width="{w-8}" height="{h*.45}" rx="{h*.22}" fill="url(#gloss)"/>')
    tx = x + 14
    if badge:
        body += (f'<rect x="{tx}" y="{y+5}" width="{bw}" height="{bw}" rx="5" fill="#fff"/>'
                 f'<text x="{tx+bw/2}" y="{y+5+bw/2+5}" text-anchor="middle" font-family="{UI}" font-size="14" font-weight="700" fill="{c2}">{esc(badge)}</text>')
        tx += bw + 10
    body += (f'<text x="{tx}" y="{y+h/2+fs*.36}" font-family="{UI}" font-size="{fs}" font-weight="600" fill="#fff" filter="url(#lbl)">{esc(sc["text"])}</text></g>')
    return svg(w + 20, h + 20, body)


SOCIALS = CFG.get("socials", [])
for sc in SOCIALS:
    write(f'social-{slugify(sc["slug"])}.svg', social_pill(sc))


# ================================================================== README.md + cleanup
def _tile(m, prefix, width):
    alt = f'{m["name"]} · {m["desc"]} · {m["tech"]}'.replace('"', "'")
    return f'<a href="{m["url"]}"><img src="assets/aero/{prefix}-{m["slug"]}.svg" width="{width}" alt="{alt}"/></a>'


live = [m for m in FEATURED + COURSE if m["live"]]
readme = [
    '<div align="center">', '',
    '<!-- GENERATED by scripts/render_assets.py — edit profile.config.json, not this file. See CLAUDE.md. -->', '',
    f'<img src="assets/aero/desktop.svg" width="100%" alt="{USER}\'s desktop: a glassy terminal saying hello world, about_me.txt in Notepad, shark.exe the headphone shark, and a flip phone, on a green-hill wallpaper with a cat"/>', '',
    f'<img src="assets/aero/explorer.svg" width="100%" alt="Computer ▸ {USER} ▸ Projects"/>', '',
    " ".join(_tile(m, "project", "32%") for m in FEATURED), '',
]
if COURSE:
    readme += [" ".join(_tile(m, "course", "48%") for m in COURSE), '']
links = [f'[{m["name"]}]({m["live"]})' for m in live]
readme += [f'<sub>▶ **live demos:** {" · ".join(links)} &nbsp;|&nbsp; [all repositories →](https://github.com/{USER}?tab=repositories)</sub>'
           if links else f'<sub>[all repositories →](https://github.com/{USER}?tab=repositories)</sub>', '']
act_alt = "; ".join(f"{d} {r}: {m}" for d, r, m, _ in ACTIVITY).replace('"', "'")
skill_alt = ", ".join(s[1].split(" — ")[0] for s in CFG["skills"]).replace('"', "'")
readme += [f'<img src="assets/aero/activity.svg" width="100%" alt="Recent activity: {act_alt}"/>', '',
           f'<img src="assets/aero/skills.svg" width="100%" alt="Installed skills: {skill_alt}"/>', '',
           f'<a href="https://github.com/{USER}"><img src="assets/aero/footer.svg" width="100%" alt="thanks for stopping by :) · reach out at github.com/{USER} · made by arpita"/></a>', '',
           *([" ".join(f'<a href="{sc["url"]}"><img src="assets/aero/social-{slugify(sc["slug"])}.svg" alt="{esc(sc["text"])}"/></a>' for sc in SOCIALS), ''] if SOCIALS else []),
           '<sub>✦ you are visitor no. ✦</sub><br/>',
           f'<img src="https://komarev.com/ghpvc/?username={USER}&label=visitors&color=1fa9d8&style=for-the-badge" alt="visitor counter"/>', '',
           '</div>', '']
with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(readme))
print("README.md written")

for fn in os.listdir(OUT):  # drop tiles for projects that are no longer shown
    if fn.endswith(".svg") and fn not in WRITTEN:
        os.remove(os.path.join(OUT, fn))
        print("removed stale", fn)
