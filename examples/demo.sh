#!/bin/bash
# End-to-end demo with fake lanes: prep a toy repo, run the card (first lane refuses, the next one commits), show the ledger.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd); tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp -r "$here/examples/toy-repo" "$tmp/toy"; cd "$tmp/toy"
git init -q -b main; git config user.name demo; git config user.email demo@example.com
git add -A; git commit -q -m "toy repo"
cd "$tmp"; git clone -q --bare toy origin.git     # the "forge": a local bare repo
cp "$here/agent-team.example.toml" cfg.toml
sed -i "s#examples/lanes#$here/examples/lanes#g; s#work/#$tmp/work/#g" cfg.toml
AT="$here/bin/agent-team --config $tmp/cfg.toml"
$AT prep "$tmp/origin.git" main TOY-1 "$here/examples/toy-card.md"
echo "--- private file on disk in the workspace? (expect no)"; ls "$tmp/work/cards/TOY-1/clients" 2>&1 | head -1 || true
$AT run TOY-1
echo "--- ledger"; $AT ledger | cut -c1-200
echo "--- commit and its attribution note"; git -C "$tmp/work/cards/TOY-1" log --oneline -2; git -C "$tmp/work/cards/TOY-1" notes --ref=agents show HEAD
