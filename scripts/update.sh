#!/usr/bin/env bash
# Refresh the profile: fetch latest public repos/commits, regenerate graphics + README,
# commit only if something changed, and push to main.
#
#   scripts/update.sh            # full run (fetch, render, commit, push)
#   NO_PUSH=1 scripts/update.sh  # everything except the push
#   NO_FETCH=1 scripts/update.sh # re-render from the committed data/github.json
#
# Optional env: GITHUB_TOKEN / GH_TOKEN (API rate limit), PYTHON (default python3),
# GIT_AUTHOR_NAME / GIT_AUTHOR_EMAIL (commit identity; defaults to the profile owner's noreply).
set -euo pipefail
cd "$(dirname "$0")/.."

BRANCH=main
USER_NAME=$(python3 -c 'import json;print(json.load(open("profile.config.json"))["username"])')

# 1. start from a clean, current main so the push is a fast-forward
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "error: tracked files have uncommitted changes; commit or stash them first" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi
git fetch --quiet origin "$BRANCH"
git checkout --quiet "$BRANCH"
git merge --quiet --ff-only "origin/$BRANCH"

# 2. python env with Pillow (created once, gitignored)
if [ ! -x .venv/bin/python ]; then
  "${PYTHON:-python3}" -m venv .venv
  .venv/bin/pip install --quiet -r scripts/requirements.txt
fi

# 3. fetch + render
[ "${NO_FETCH:-0}" = 1 ] || .venv/bin/python scripts/fetch_github.py
.venv/bin/python scripts/render_assets.py

# 4. commit only generated outputs, only when they changed
git add -A README.md assets/aero assets/icons/derived data/github.json
if git diff --cached --quiet; then
  echo "profile already up to date; nothing to commit"
  exit 0
fi
git -c user.name="${GIT_AUTHOR_NAME:-$USER_NAME}" \
    -c user.email="${GIT_AUTHOR_EMAIL:-$USER_NAME@users.noreply.github.com}" \
    commit --quiet -m "Refresh profile from latest repos and commits"
git log --oneline -1

# 5. push
if [ "${NO_PUSH:-0}" = 1 ]; then
  echo "NO_PUSH=1: committed locally, not pushed"
else
  git push --quiet origin "$BRANCH"
  echo "pushed to origin/$BRANCH"
fi
