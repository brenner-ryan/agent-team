# The card ledger

One append-only JSON-lines file (`paths.ledger`). Every line has a UTC `ts`. Readers skip torn lines.
Routing reads it (a `lane-out` row takes a lane out of the line-up for that lane's `out_hours`); reports and the
nightly review read it too.

| kind | written by | meaning |
|---|---|---|
| `lane-run` | run | One lane run on a card: lane, model, role, seconds, outcome (`exit-N` or `out`), the commit shas it made. |
| `lane-out` | run | A lane refused (daily limit, payment, key refused). Carries the matched `reason`. The lane is out for its `out_hours`. |
| `finished` | run | The card run ended: status `ran` (a lane ran it) or `waiting` (no lane left), the lane that finished it, seconds, commit count. |
| `check` | run | A read-only review verdict (`PASS`/`FAIL`) with the reviewer's lane and model. |

Commits also get a git note on the `agents` ref (`card=... lane=... model=... role=...`). Notes follow commits through
rebase and amend and never change a commit message, so "which model actually did this" survives a squash.
