"""Run one prepared card: ask the router for a lane, run it, and when the lane refuses (out) move to the next one
on the same workspace. Every run and every refusal is a ledger row; every commit gets an attribution note."""
from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from pathlib import Path

from . import ledger
from .config import Config, ConfigError
from .lanes import model_family, pick
from .prep import ID_RE, PRIVATE_MARK, git

PROMPT = ("Read .card-prompt.md in this directory and do the card exactly. "
          "Commit your work with git when the tests pass. Do not push.")


def expand(cmd: list[str], **kw: str) -> list[str]:
    return [a.format(**kw) for a in cmd]


def invoke(cfg: Config, lane: str, model: str, ws: Path, card: str, prompt: str, out: Path, timeout: int | None = None,
           first_output: float | None = None) -> int:
    """Run the lane's command in the workspace: stdin closed, output to a file, a silence watchdog, an overall timeout.
    Returns the exit code (124 when killed by either timer)."""
    cmd = expand(cfg.lanes[lane]["command"], model=model, workspace=str(ws), card=card, prompt=prompt,
                 prompt_file=str(ws / ".card-prompt.md"))
    timeout = cfg.run_timeout if timeout is None else timeout
    first_output = cfg.first_output_timeout if first_output is None else first_output
    start = time.time()
    with open(out, "w") as fh:
        p = subprocess.Popen(cmd, cwd=ws, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT,
                             start_new_session=True, env={**os.environ, "AGENT_TEAM_CARD": card})
        while p.poll() is None:
            waited = time.time() - start
            silent = first_output and waited > first_output and out.stat().st_size == 0
            if silent or waited > timeout:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                fh.write(f"\nkilled: {'no output in %ss' % first_output if silent else 'timeout'}\n")
                return 124
            time.sleep(0.05)
        return p.returncode


def attribute(cfg: Config, ws: Path, card: str, lane: str, model: str, role: str, before: str, secs: int, outcome: str) -> None:
    """One ledger row and a git note per commit the run made, so the record says which model did the work."""
    try:
        shas = git(ws, "rev-list", f"{before}..HEAD" if before else "HEAD").split()
    except RuntimeError:
        shas = []
    for c in shas:
        subprocess.run(["git", "-C", str(ws), "-c", "user.name=agent-team", "-c", "user.email=agent-team@localhost", "notes",
                        "--ref=agents", "add", "-f", "-m", f"card={card} lane={lane} model={model} role={role}", c],
                       capture_output=True)
    ledger.append(cfg.ledger, {"kind": "lane-run", "card": card, "lane": lane, "model": model, "role": role,
                               "seconds": secs, "outcome": outcome, "commits": shas})


def run_card(cfg: Config, card: str, role: str = "build") -> dict:
    if not ID_RE.match(card or ""):
        raise ConfigError("bad card id")
    ws = cfg.cards_home / card
    if not (ws / ".card-prompt.md").is_file():
        raise ConfigError(f"no prepared workspace at {ws}")
    lanes_file = ws / ".card-lanes"   # the card says which lanes the work truly needs; absent = the config default
    allowed = [x for x in re.split(r"[,\s]+", lanes_file.read_text().strip()) if x] if lanes_file.is_file() else cfg.default_lanes
    private = (ws / ".git" / PRIVATE_MARK).exists()
    log = cfg.cards_home / f"{card}.log"
    log.write_text("")
    start, tried, status, lane, model = time.time(), [], "waiting", "none", ""
    while True:
        got = pick(cfg, role, allowed, tried, private=private)
        if not got:
            break
        lane, model = got
        try:
            before = git(ws, "rev-parse", "-q", "--verify", "HEAD")
        except RuntimeError:
            before = ""
        t0 = time.time()
        rc, out = 1, log.with_suffix(f".{len(tried) + 1}.out")
        for attempt in range(1, cfg.attempts + 1):
            note = "Continue the unfinished card: check git status and git log first. " if attempt > 1 else ""
            rc = invoke(cfg, lane, model, ws, card, note + PROMPT, out)
            if rc != 124 or "no output" not in out.read_text():
                break
            log.write_text(log.read_text() + f"attempt {attempt} on {lane}: silent, retrying\n")
        text = out.read_text()
        log.write_text(log.read_text() + f"lane={lane} model={model}\n{text}")
        m = re.search(cfg.out_pattern, text, re.I)
        secs = int(time.time() - t0)
        if m:   # refused: the lane is out; the next lane takes the same workspace
            ledger.append(cfg.ledger, {"kind": "lane-out", "lane": lane, "card": card, "reason": m.group(0)})
            attribute(cfg, ws, card, lane, model, role, before, secs, "out")
            tried.append(lane)
            continue
        attribute(cfg, ws, card, lane, model, role, before, secs, f"exit-{rc}")
        status = "ran"
        break
    if status != "ran":
        lane = "none"
    try:
        commits = int(git(ws, "rev-list", "--count", "origin/HEAD..HEAD"))
    except (RuntimeError, ValueError):
        commits = 0
    row = {"kind": "finished", "card": card, "status": status, "lane": lane, "model": model,
           "seconds": int(time.time() - start), "commits": commits}
    ledger.append(cfg.ledger, row)
    return row


def check_card(cfg: Config, card: str, kind: str = "check") -> str:
    """Read-only review on a model of another family than the author's. Writes <card>.<kind>.txt; first line PASS/FAIL."""
    ws = cfg.cards_home / card
    fam = None
    for r in reversed(ledger.rows(cfg.ledger)):
        if r.get("kind") == "lane-run" and r.get("card") == card and r.get("role") == "build":
            fam = model_family(cfg, r.get("model", ""))
            break
    private = (ws / ".git" / PRIVATE_MARK).exists()
    got = pick(cfg, "check", cfg.default_lanes, author_family=fam, private=private)
    verdict = cfg.cards_home / f"{card}.{kind}.txt"
    if not got:
        verdict.write_text("FAIL\nno reviewer lane available (none of another family, or none allowed to see the data)\n")
        return "FAIL"
    lane, model = got
    focus = {"check": "is every item in the card really done (not stubbed), are the tests real, anything unsafe",
             "security": "security only: injection from data rendered without escaping, unexpected network calls, "
                         "secrets or private data committed, unsafe file handling, leaks in exports"}[kind]
    prompt = (f"You are the {kind.upper()} reviewer for card {card}. Read-only: do not edit, commit or push. The card is in "
              f".card-prompt.md. Review `git diff origin/HEAD..HEAD` against it: {focus}. Run the tests. Reply: first line "
              "PASS or FAIL, then at most 12 findings with file:line. Only real defects.")
    invoke(cfg, lane, model, ws, card, prompt, verdict)
    first = (verdict.read_text().strip().splitlines() or [""])[0].strip().upper()
    ledger.append(cfg.ledger, {"kind": "check", "card": card, "check": kind, "lane": lane, "model": model, "verdict": first})
    return first
