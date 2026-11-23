#!/usr/bin/env bash
# Pull the shared (non-sport) code from another branch, keeping your own sport plugin.
#
#   bash tools/pull-shared.sh <branch>        e.g.  friend/triathlon   or   upstream/main
#
# Each branch has one plugin folder under sports/ (main: sports/martial,
# triathlon: sports/triathlon). This merges <branch> but:
#   - keeps your sports/<yours>/ exactly as it is (their branch deleted it), and
#   - leaves their sports/<theirs>/ out.
# So you get their changes to everything else (running, strength, sync, …) with
# normal merge history, and the next pull only brings newer commits.
#
# Fetch first, e.g.:  git remote add friend https://github.com/<them>/<repo>.git && git fetch friend
set -euo pipefail

ref="${1:-}"
if [ -z "$ref" ]; then
  echo "Usage: bash tools/pull-shared.sh <branch>   (e.g. friend/triathlon or upstream/main)"; exit 1
fi
cd "$(git rev-parse --show-toplevel)"
git rev-parse --verify -q "$ref^{commit}" >/dev/null || { echo "Unknown branch '$ref' — did you git fetch?"; exit 1; }
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Commit or stash your changes first."; exit 1
fi

plugins_in() {   # plugin folders (sports/<name>/__init__.py) in a commit
  git ls-tree -d --name-only "$1:sports" 2>/dev/null | while read -r n; do
    git cat-file -e "$1:sports/$n/__init__.py" 2>/dev/null && echo "$n"
  done
}
mine=$(plugins_in HEAD)
theirs=$(plugins_in "$ref")
echo "Your plugin: ${mine:-none} · theirs: ${theirs:-none}"

set +e
git merge --no-commit --no-ff "$ref" >/dev/null 2>&1
set -e
if ! git rev-parse -q --verify MERGE_HEAD >/dev/null; then
  echo "Already up to date with $ref."; exit 0
fi

# Keep your plugin as it is, drop theirs
for p in $mine; do
  git checkout HEAD -- "sports/$p"
done
for p in $theirs; do
  case " $mine " in *" $p "*) continue ;; esac
  git rm -r -q --cached --ignore-unmatch "sports/$p" >/dev/null
  rm -rf "sports/$p"
done

conflicts=$(git diff --name-only --diff-filter=U)
if [ -n "$conflicts" ]; then
  echo "Merged, but these shared files need fixing by hand:"
  echo "$conflicts" | sed 's/^/  /'
  echo "Fix them, then: git add <files> && git commit   (or git merge --abort to undo)"
  exit 1
fi
git commit -q -m "Pull shared code from $ref (keeping sports/${mine:-})"
echo "Done: shared code from $ref merged. Check it runs, then push."
