"""Prepare a card workspace: fresh clone, own branch, no push remote, private paths withheld, prompt dropped in."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from .config import Config, ConfigError

ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
BASE_RE = re.compile(r"^[A-Za-z0-9._/-]+$")
NO_PUSH = "https://example.invalid/no-push"
PRIVATE_MARK = "agent-team-private"  # lives in .git, so it is never committed


def git(ws: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(ws), *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def check_prompt(cfg: Config, prompt: Path) -> Path:
    """With prompts_dir set, only a regular, non-symlink .md file inside it is accepted (a caller with elevated
    rights must not be able to copy an arbitrary file, a secret, into a worker's workspace)."""
    d = cfg.prompts_dir
    if d is None:
        if not prompt.is_file():
            raise ConfigError("no prompt file")
        return prompt
    real = prompt.resolve()
    if prompt.is_symlink() or not real.is_file() or real.suffix != ".md" or d.resolve() not in real.parents:
        raise ConfigError(f"prompt must be a regular .md file inside {d}")
    return real


def prep(cfg: Config, repo: str, base: str, card: str, prompt: Path, keep_private: bool = False) -> Path:
    if not ID_RE.match(card):
        raise ConfigError("bad card id")
    if not BASE_RE.match(base):
        raise ConfigError("bad base branch")
    prompt = check_prompt(cfg, prompt)
    ws = cfg.cards_home / card
    if ws.exists():
        shutil.rmtree(ws)
    ws.parent.mkdir(parents=True, exist_ok=True)
    src = cfg.clone_source.format(repo=repo)
    subprocess.run(["git", "clone", "-q", src, str(ws)], check=True, capture_output=True)
    git(ws, "checkout", "-q", "-B", f"card/{card}", f"origin/{base}")
    name, email = cfg.git_user
    git(ws, "config", "user.name", name)
    git(ws, "config", "user.email", email)
    git(ws, "config", "push.default", "nothing")
    git(ws, "remote", "set-url", "--push", "origin", NO_PUSH)   # the worker cannot push; the launcher ships
    git(ws, "config", "core.sharedRepository", "group")         # a second OS user (another CLI lane) can write objects
    git(ws, "config", "notes.rewriteRef", "refs/notes/agents")  # attribution notes follow rebase and amend
    pf = ws / cfg.private_paths_file
    if pf.is_file() and not keep_private:
        # Sparse checkout: private files are never on disk, and the index still has them, so no commit can delete them.
        pats = ["/*"]
        for line in pf.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                pats.append("!/" + line.lstrip("/"))
        git(ws, "sparse-checkout", "set", "--no-cone", *pats)
    elif keep_private:
        (ws / ".git" / PRIVATE_MARK).write_text("private files are on disk: only no-retain, no-train models may run\n")
    shutil.copyfile(prompt, ws / ".card-prompt.md")
    with open(ws / ".git" / "info" / "exclude", "a") as f:
        f.write(".card-prompt.md\n")
    for p in (ws, *ws.rglob("*")):
        try:
            os.chmod(p, p.stat().st_mode | 0o060 | (0o010 if p.is_dir() else 0))
        except OSError:
            pass
    return ws
