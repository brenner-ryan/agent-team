#!/bin/bash
# A fake reviewer: passes when the diff contains the echoed file.
if git diff origin/HEAD..HEAD --stat | grep -q ECHO.md; then echo PASS; echo "no findings"; else echo FAIL; echo "nothing changed"; fi
