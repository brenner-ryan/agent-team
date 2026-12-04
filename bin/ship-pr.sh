#!/bin/bash
# ship-pr.sh <card> <repo-dir> "<title>": ship a finished card branch, but only when BOTH reviews passed.
#
#   1. refuse unless <cards_home>/<card>.check.txt and <card>.security.txt both start with PASS;
#   2. push the card branch to the real remote (the worker has none);
#   3. open (or reuse) the pull request, wait for CI, merge when green.
#
# Steps 2-3 need a forge CLI. By default this script is a dry run and only prints them
# (AGENT_TEAM_SHIP=1 to run for real; SHIP_CMD_* hooks below are where a forge goes).
# The forge steps are commands you supply, so nothing here names a forge:
#   SHIP_PUSH   "<cmd>"   push the branch            (receives $CARD and $BRANCH in the environment)
#   SHIP_OPEN   "<cmd>"   open or reuse the PR
#   SHIP_WAIT   "<cmd>"   exit 0 when CI is green
#   SHIP_MERGE  "<cmd>"   merge
set -uo pipefail
card=${1:?card}; repo=${2:?repo-dir}; title=${3:-$1}
home=${CARDS_HOME:-$HOME/.agent-team/cards}
branch=card/$card
for kind in check security; do
  f=$home/$card.$kind.txt
  [ -f "$f" ] && [ "$(head -1 "$f" | tr -d '[:space:]')" = PASS ] || { echo "refused: $kind review is not PASS ($f)" >&2; exit 1; }
done
export CARD=$card BRANCH=$branch TITLE=$title REPO=$repo
for step in PUSH OPEN WAIT MERGE; do
  var=SHIP_$step; cmd=${!var:-}
  [ -n "$cmd" ] || { echo "dry-run: $step (set $var)"; continue; }
  if [ "${AGENT_TEAM_SHIP:-0}" = 1 ]; then
    (cd "$repo" && bash -c "$cmd") || { echo "$card: $step failed" >&2; exit 1; }
    echo "$card: $step ok"
  else
    echo "dry-run: $step: $cmd"
  fi
done
