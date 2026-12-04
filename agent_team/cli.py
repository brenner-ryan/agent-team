"""agent-team prep | run | pick | check | ledger"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import ledger, lanes, prep as prep_mod, run as run_mod
from .config import ConfigError, load


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="agent-team")
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep", help="prepare a card workspace")
    p.add_argument("repo"); p.add_argument("base"); p.add_argument("card"); p.add_argument("prompt")
    p.add_argument("--keep-private", action="store_true", help="leave private paths on disk (only no-retain, no-train models run)")
    r = sub.add_parser("run", help="run a prepared card on the lane the router picks")
    r.add_argument("card")
    c = sub.add_parser("check", help="read-only review of a finished card")
    c.add_argument("card"); c.add_argument("--kind", choices=["check", "security"], default="check")
    k = sub.add_parser("pick", help="print the lane and model the router would pick")
    k.add_argument("--role", default="build"); k.add_argument("--allowed"); k.add_argument("--private", action="store_true")
    k.add_argument("--author-family")
    sub.add_parser("ledger", help="print the ledger")
    a = ap.parse_args(argv)
    try:
        cfg = load(a.config)
        if a.cmd == "prep":
            print(prep_mod.prep(cfg, a.repo, a.base, a.card, Path(a.prompt), a.keep_private))
        elif a.cmd == "run":
            row = run_mod.run_card(cfg, a.card)
            print(f"card={a.card} status={row['status']} lane={row['lane']} seconds={row['seconds']} commits={row['commits']}")
        elif a.cmd == "check":
            print(run_mod.check_card(cfg, a.card, a.kind))
        elif a.cmd == "pick":
            allowed = a.allowed.split(",") if a.allowed else cfg.default_lanes
            got = lanes.pick(cfg, a.role, allowed, private=a.private, author_family=a.author_family)
            print(f"{got[0]} {got[1]}" if got else "wait")
            return 0 if got else 3
        else:
            for row in ledger.rows(cfg.ledger):
                print(json.dumps(row, sort_keys=True))
    except (ConfigError, RuntimeError) as e:
        print(f"agent-team: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
