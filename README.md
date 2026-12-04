# agent-team

A small system for running a team of AI coding agents on cards (units of work) so that the expensive model does
judgment and the cheap ones do the typing, nothing private reaches a model that keeps or trains on prompts, and
every claim an agent makes can be checked against a record.

It is the extracted, generalized core of a personal setup (the orchestration is weeks old; the card runner only days old): a card runner, a lane router,
a privacy rule enforced in code, a review gate before merge, and the role prompts that make an orchestrator, a
supervisor and workers behave. Standard library only (Python 3.11+, git, bash). No framework.

## The problem

Three things went wrong with "just let the agent do it":

1. **Cost.** A frontier model drafting boilerplate burns the subscription. Free and cheap models can draft; they
   cannot be trusted to judge. The split has to be built in, not remembered.
2. **Data.** Free tiers often log prompts and train on them. Some files (a client's data) must never go there. A rule in
   a prompt ("do not read the clients folder") is a request. The rule has to be a property of the workspace and the router.
3. **Drift.** A session that talks, plans and builds loses the plot. The thing that talks to the human should not
   build; the thing that builds should get one card and a clean directory; someone other than the author should review.

## How a request becomes a merge

```mermaid
flowchart LR
    H[Request from the human] --> O[Orchestrator<br/>requirements, card, verify]
    O -->|card + prompt| P[prep<br/>fresh clone, no push remote,<br/>private paths withheld]
    P --> R{router<br/>model first, then cheapest lane<br/>that may see the data}
    R -->|free| L1[free lane]
    R -->|flat-rate| L2[subscription CLI lane]
    R -->|metered| L3[paid lane]
    L1 -->|refused: limit, 402, key| R
    L2 -->|refused| R
    L1 --> W[Worker commits in its workspace]
    L2 --> W
    L3 --> W
    W --> C[Checks<br/>reviewer of another model family<br/>+ security review]
    C -->|both PASS| S[ship: push, PR]
    C -->|FAIL: remake| P
    S --> CI[CI] -->|green| M[Merge]
    CI -->|red| P
    SUP[Supervisor<br/>reads ledger and screens,<br/>fixes the pipe, never the work] -.reviews.-> W
    SUP -.reviews.-> C
    LEDGER[(card ledger)] --- R
    LEDGER --- W
    LEDGER --- SUP
```

- **Orchestrator** (`docs/orchestrator.md`) turns the request into a verified card and checks what comes back. It does not build and does not pick who builds.
- **prep** gives each card a disposable clone on its own branch. The worker has no push remote; the launcher ships.
- **Router** (`agent_team/lanes.py`) picks the model first (by role and tier), then the cheapest lane that serves it: free, then flat-rate subscription, then metered, then local. A lane that refuses (daily limit, payment required, key refused) is marked out in the ledger and the same workspace moves to the next lane. We never cap usage in our code; the provider's key enforces limits and we only react to refusals.
- **Checks** run a read-only review on a model of a different family than the author, and a security-only review. `bin/ship-pr.sh` refuses unless both say `PASS`.
- **Supervisor** (`docs/supervisor.md`) is the human-facing session that watches the whole thing, fixes broken plumbing, and relays real decisions. It does not do the work itself.

## Why these lanes

| Lane class | Used for | Why |
|---|---|---|
| free (rate-limited free tiers) | first drafts of well-specified cards | costs nothing; expected to run out each day, and the router moves on when it does |
| subscription CLIs | drafts that need a stronger model, reviews | flat-rate, resets monthly, so it is cheaper than metered use |
| paid API | overflow, and work that must stay on a no-retention route | metered, so last in line |
| frontier model | orchestration, requirements, judging results | judgment is the one thing not delegated to the cheap tiers |

The ordering is a table (`lanes.py: CATEGORY_ORDER`), not code that names a lane. Adding or dropping a lane is a config edit.

## The private-data rule

Nothing is private by default; named files are. A repo lists private paths in `.private-paths`.

- `prep` withholds them with a sparse checkout: they are never on disk in the worker's workspace, and since they stay in the index no commit can delete them (tested).
- `prep --keep-private` puts them on disk and writes a marker. The router then only considers models that are **stated** to neither retain nor train on prompts. The facts live per model in the config; **unknown counts as retaining and training** (fail closed).
- The test is the model's data policy, not its price: a paid model can be fine and a free one not.

## Honest limits and what failed

- **Free-model output needed supervisor fixes.** Cards run on free models regularly came back with stubbed tests, an escaping bug, or a merge conflict resolved by dropping one side. The answer was not a better prompt; it was the review gate plus a supervisor reading the diffs. The checks catch many of these, not all. Treat a free-lane commit as a draft.
- **Reviews are policy, not sandboxing.** A reviewer lane is told not to edit. Nothing but its prompt stops it. Run reviewers under a separate OS user if that matters to you.
- **An agent CLI can hang at start-up** with no output. Hence the silence watchdog (`first_output_timeout_seconds`), which kills and retries.
- **Multi-user git permissions lose work.** When two lanes run as different OS users in one workspace, object directories need group-writable permissions or the second lane's commits fail to write. `prep` sets `core.sharedRepository=group` for this reason; it is not a complete multi-user story.
- **A designed share mechanism was never wired.** The plan was for every available lane to carry a steady share of work (pace = target share minus actual share). The pace inputs were never computed, so the router orders by cost category only, and a lane that is free and healthy is used until it is out. See `docs/why.md`.
- **A "free" model failed the privacy test on the model, not the price.** The free model in use at the time ran on a vendor trial endpoint that logs prompts and may train on them. That is what moved the privacy rule from a per-lane flag to per-model facts.
- **Lanes were first tested with fakes.** Each lane was built and tested against fakes and only met real limits in production (an empty sandbox, no shell, a stale mirror, a 4000-token completion cap that cut multi-file drafts). The lesson was a real end-to-end canary per lane. This repo ships fakes only; if you add a real lane, add the canary.
- **Not ported:** the lifecycle state machine that gates which stage may start on which model, the rolling-allowance meter for subscription usage, hold files, usage and credit parsing, and the nightly said-versus-done review (designed, `docs/said-vs-done.md`, not built here).
- A token or a file that reaches a model is gone. This repo makes the easy path safe; it does not make a determined mistake impossible.

## Run it

```sh
python3 -m pytest -q                 # 37+ tests, including the safety gate over the tree and its history
bash examples/demo.sh                # toy repo, fake lanes: first lane is "refused", the next commits
python3 scripts/safety_gate.py       # the publish gate
```

Real use:

```sh
cp agent-team.example.toml agent-team.toml     # edit paths, lanes (command templates), models (retains/trains)
bin/agent-team prep ./my-repo main CARD-1 prompt.md       # [--keep-private]
bin/agent-team run CARD-1                                  # routes, falls through, writes the ledger
bin/agent-team check CARD-1 --kind check                   # reviewer of another family
bin/agent-team check CARD-1 --kind security
SHIP_PUSH='git push origin HEAD' bin/ship-pr.sh CARD-1 ./my-repo "title"   # dry run unless AGENT_TEAM_SHIP=1
```

A lane is a command template. `{model}`, `{workspace}`, `{card}`, `{prompt}`, `{prompt_file}` are substituted; it runs
in the workspace with stdin closed. Whatever you put there (an agent CLI in non-interactive mode, a script) is the lane.

## Layout

```
agent_team/     config, lanes (router), prep, run (runner, check, attribution), ledger, cli
bin/            agent-team, ship-pr.sh
scripts/        safety_gate.py and its hashed denylist
examples/       toy repo, toy card, fake lanes, demo.sh
docs/           role prompts, lifecycle, lanes, ledger, design notes
tests/
```

## Safety gate

`scripts/safety_gate.py` scans every tracked and untracked-unignored file, every path, every commit message and every
line added in history for secrets, IP addresses, mesh-VPN hostnames, home-directory paths, email addresses and
private names. Names are kept as SHA-256 hashes in `scripts/denylist.sha256` so the list does not publish what it forbids;
an optional gitignored `safety-denylist.local` holds plain words. It uses gitleaks too when installed. It is a test, so
`pytest` fails if the tree is dirty. Hashes of common words can be guessed by anyone with a dictionary; the list defends
against accidents, not against someone trying to find your private names.

## License

MIT (see `LICENSE`).
