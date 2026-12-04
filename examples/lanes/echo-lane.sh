#!/bin/bash
# A fake lane: "does" the card by echoing the prompt into ECHO.md and committing it. Usage: echo-lane.sh <model> <prompt-file>
set -e
echo "model: $1"
{ echo "# echoed by $1"; cat "$2"; } > ECHO.md
git add ECHO.md
git commit -q -m "echo lane: do the card"
echo "committed"
