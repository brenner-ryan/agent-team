"""Config loading. One TOML file holds paths, git identity, the lane table and the model catalog."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_OUT_PATTERN = (
    r"free-models-per-day[a-z-]*|insufficient (credits|balance)|status(Code)?[=: ]+402|payment required"
    r"|key (is )?disabled|usage limit reached|out of credits|credit limit|monthly limit|exceed your available credits"
)


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    raw: dict
    base: Path  # directory of the config file; relative paths in it resolve against this

    def _path(self, key: str, default: str | None = None) -> Path | None:
        v = self.raw.get("paths", {}).get(key, default)
        if v in (None, ""):
            return None
        p = Path(os.path.expandvars(str(v))).expanduser()
        return p if p.is_absolute() else (self.base / p).resolve()

    @property
    def cards_home(self) -> Path:
        return self._path("cards_home", "~/.agent-team/cards")

    @property
    def ledger(self) -> Path:
        return self._path("ledger", "~/.agent-team/ledger/cards.jsonl")

    @property
    def prompts_dir(self) -> Path | None:
        """When set, prep only accepts a prompt file that lives here (the guard for a sudo-style caller)."""
        return self._path("prompts_dir")

    @property
    def git_user(self) -> tuple[str, str]:
        g = self.raw.get("git", {})
        return g.get("user_name", "Example Author"), g.get("user_email", "author@example.com")

    @property
    def default_lanes(self) -> list[str]:
        return list(self.raw.get("defaults", {}).get("allowed_lanes", self.raw.get("lanes", {}).keys()))

    @property
    def out_pattern(self) -> str:
        return self.raw.get("defaults", {}).get("out_pattern", DEFAULT_OUT_PATTERN)

    @property
    def attempts(self) -> int:
        return int(self.raw.get("defaults", {}).get("attempts", 3))

    @property
    def run_timeout(self) -> int:
        return int(self.raw.get("defaults", {}).get("run_timeout_seconds", 2700))

    @property
    def first_output_timeout(self) -> float:
        """Seconds a lane may stay silent before it is killed and retried (0 = off). Guards a hung agent start-up."""
        return float(self.raw.get("defaults", {}).get("first_output_timeout_seconds", 180))

    @property
    def clone_source(self) -> str:
        """Template for the clone source; {repo} is the first argument of prep. A path or a URL, never a forge CLI."""
        return self.raw.get("defaults", {}).get("clone_source", "{repo}")

    @property
    def private_paths_file(self) -> str:
        return self.raw.get("defaults", {}).get("private_paths_file", ".private-paths")

    @property
    def lanes(self) -> dict:
        return self.raw.get("lanes", {})

    @property
    def models(self) -> dict:
        return self.raw.get("models", {})

    @property
    def roles(self) -> dict:
        return self.raw.get("roles", {"build": ["free-draft", "mid"], "check": ["mid", "frontier"], "adversary": ["frontier"]})


def find_config(explicit: str | None = None) -> Path:
    for cand in (explicit, os.environ.get("AGENT_TEAM_CONFIG"), "agent-team.toml"):
        if cand and Path(cand).is_file():
            return Path(cand).resolve()
    raise ConfigError("no config: pass --config, set AGENT_TEAM_CONFIG, or put agent-team.toml in the current directory")


def load(explicit: str | None = None) -> Config:
    path = find_config(explicit)
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    cfg = Config(raw, path.parent)
    for name, lane in cfg.lanes.items():
        if not isinstance(lane.get("command"), list) or not lane["command"]:
            raise ConfigError(f"lane {name}: command must be a non-empty list")
        if lane.get("category") not in ("free", "subscription", "paid", "local"):
            raise ConfigError(f"lane {name}: category must be free, subscription, paid or local")
    return cfg
