#!/bin/bash
# Versions of the data and of the model in use, with DVC. In WSL, from the project folder:
#   bash versions/manage.sh save            # keeps the present data, and commits its fingerprints
#   bash versions/manage.sh list
#   bash versions/manage.sh back <commit>   # the data as it was; back HEAD = the latest version again
# Git only holds the small versions/*.dvc files. The data itself is in .dvc/cache, copied to the backup if there is one:
#   dvc remote add --local -d backup <folder>
set -euo pipefail
cd "$(dirname "$0")/.."
export DVC_NO_ANALYTICS=1
dvc() { "${DVC:-$HOME/.venvs/dvc/bin/dvc}" "$@"; }
fail() { echo "$*" >&2; exit 1; }
INTERRUPTED=.dvc/tmp/going_back           # there while files are being replaced
unchanged() { [ "$(dvc status --json)" = "{}" ]; }

case ${1:-} in
save)
    [ ! -e "$INTERRUPTED" ] || fail "The last return was interrupted: finish it first, with back <commit>."
    [ -z "$(ls -A data/dataset/unfinished 2>/dev/null)" ] || fail "A day is being simulated: wait for its end, or delete data/dataset/unfinished."
    git diff --quiet HEAD -- versions/*.dvc || echo "These are older data: they become the latest version."
    dvc commit -q -f versions/*.dvc
    git add versions/*.dvc
    if git diff --cached --quiet -- versions/*.dvc; then
        echo "Nothing new since the last version."
    else
        days=$(ls -d data/dataset/day-* | wc -l)
        learned=$(grep -o '"train_days": \[[^]]*\]' data/model/model_info.json | grep -oE '[0-9]+' | sort -n | sed -n '1p;$p' | paste -sd-)
        git commit -q -m "Data version: $days days, model learned from days $learned" -- versions/*.dvc
        git log -1 --format='Saved: %h %s'
    fi
    if [ -n "$(dvc remote list)" ]; then dvc push -q && echo "Backup up to date."; else echo "No backup folder: see the top of this file."; fi ;;
list)
    git log --format='%h  %ad  %s' --date=format:'%Y-%m-%d %H:%M' -- versions/*.dvc ;;
back)
    [ -n "${2:-}" ] || fail "Give a commit of the list, or HEAD."
    git cat-file -e "$2:versions/dataset.dvc" 2>/dev/null || fail "$2 is not a version of the data: see the list."
    locked=$(find data/dataset data/model data/city data/training \( -type d -o -type f \) ! -writable | head -n 1)
    [ -z "$locked" ] || fail "$locked cannot be replaced by $(whoami): nothing has been changed. See its owner with ls -l."
    # DVC cannot compare without its cache: the backup gives it back
    [ -e "$INTERRUPTED" ] || unchanged || dvc fetch -q 2>/dev/null || true
    # after an interruption, the files are a mixture of two saved versions; DVC itself still refuses to delete an unknown file
    [ -e "$INTERRUPTED" ] || unchanged || fail "The present data are not saved: they would be lost. Run save first."
    touch "$INTERRUPTED"
    git restore --source="$2" --worktree -- versions/*.dvc
    dvc checkout -q || dvc pull -q                       # not in the cache any more: from the backup
    unchanged || fail "This version could not be restored completely: run the same command again."
    rm "$INTERRUPTED"
    echo "The data and the model are those of $(git log -1 --format='%h (%s)' "$2")." ;;
*)
    sed -n '2,5p' "$0"; exit 1 ;;
esac
