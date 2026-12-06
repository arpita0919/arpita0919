#!/usr/bin/env python3
"""Fetch public repos and recent commits for the profile owner into data/github.json.

Uses the public GitHub REST API. A token is optional (GITHUB_TOKEN or GH_TOKEN) and
only raises the rate limit; unauthenticated runs need ~2 requests per repo.

The output is deliberately stable: no fetch timestamps, sorted keys, and repos listed
in profile.config.json "exclude_repos" (plus the profile repo itself) are skipped, so a
run with no new activity produces no diff and therefore no commit.
"""
import json
import os
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "profile.config.json")
OUT = os.path.join(ROOT, "data", "github.json")
API = "https://api.github.com"
COMMITS_PER_REPO = 10


HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "profile-readme-builder",
}
_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
if _TOKEN:
    HEADERS["Authorization"] = f"Bearer {_TOKEN}"


def _get_curl(path):
    """Fallback for Pythons without a CA bundle (e.g. python.org builds on macOS)."""
    cmd = ["curl", "-sS", "-w", "\n%{http_code}", "--max-time", "30"]
    for k, v in HEADERS.items():
        cmd += ["-H", f"{k}: {v}"]
    out = subprocess.run(cmd + [API + path], capture_output=True, text=True, check=True).stdout
    body, _, code = out.rpartition("\n")
    if code == "409":
        return []
    if not code.startswith("2"):
        raise SystemExit(f"GitHub API {code} for {path}: {body[:200]!r}")
    return json.loads(body)


def get(path):
    req = urllib.request.Request(API + path, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 409:  # empty repository: no commits yet
            return []
        raise SystemExit(f"GitHub API {e.code} for {path}: {e.read()[:200]!r}")
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            return _get_curl(path)
        raise


def main():
    with open(CONFIG) as f:
        cfg = json.load(f)
    user = cfg["username"]
    skip = set(cfg.get("exclude_repos", [])) | {user}

    repos, commits = [], {}
    page = 1
    while True:
        batch = get(f"/users/{user}/repos?per_page=100&type=owner&sort=pushed&page={page}")
        if not batch:
            break
        for r in batch:
            if r["fork"] or r["archived"] or r["private"] or r["name"] in skip:
                continue
            langs = get(f"/repos/{user}/{r['name']}/languages")
            repos.append({
                "name": r["name"],
                "description": r["description"] or "",
                "language": r["language"] or "",
                "languages": sorted(langs, key=lambda k: -langs[k]),
                "homepage": r["homepage"] or "",
                "html_url": r["html_url"],
                "pushed_at": r["pushed_at"],
                "created_at": r["created_at"],
            })
            commits[r["name"]] = [{
                "sha": c["sha"][:7],
                "date": c["commit"]["author"]["date"],
                "message": c["commit"]["message"].split("\n", 1)[0].strip(),
            } for c in get(f"/repos/{user}/{r['name']}/commits?per_page={COMMITS_PER_REPO}")]
        if len(batch) < 100:
            break
        page += 1

    repos.sort(key=lambda r: r["name"].lower())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump({"username": user, "repos": repos, "commits": commits}, f, indent=2, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print(f"fetched {len(repos)} repos, {sum(map(len, commits.values()))} commits -> {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
