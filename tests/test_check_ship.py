import subprocess
from pathlib import Path

from agent_team import config, prep, run

BIN = Path(__file__).resolve().parent.parent / "bin" / "ship-pr.sh"


def make(world):
    lanes_ = {"w": ("free", world.echo, ""), "r": ("subscription", world.reviewer, "")}
    models = {"drafter": ("alpha", "free-draft", ["w"], True, True), "same-family": ("alpha", "mid", ["r"], False, False),
              "other": ("beta", "mid", ["r"], False, False)}
    cfg = config.load(str(world.write_config(lanes_, models)))
    prep.prep(cfg, str(world.origin), "main", "C1", world.prompt)
    run.run_card(cfg, "C1")
    return cfg


def test_reviewer_is_another_family_and_writes_a_verdict(world):
    cfg = make(world)
    assert run.check_card(cfg, "C1", "check") == "PASS"
    last = [r for r in __import__("agent_team.ledger", fromlist=["x"]).rows(cfg.ledger) if r["kind"] == "check"][-1]
    assert last["model"] == "other"   # never the author's family


def test_no_reviewer_of_another_family_fails_closed(world):
    lanes_ = {"w": ("free", world.echo, ""), "r": ("subscription", world.reviewer, "")}
    models = {"drafter": ("alpha", "free-draft", ["w"], True, True), "same": ("alpha", "mid", ["r"], False, False)}
    cfg = config.load(str(world.write_config(lanes_, models)))
    prep.prep(cfg, str(world.origin), "main", "C2", world.prompt)
    run.run_card(cfg, "C2")
    assert run.check_card(cfg, "C2", "check") == "FAIL"


def test_ship_refuses_without_both_passes_and_dry_runs_with_them(world, tmp_path):
    cfg = make(world)
    env = {"PATH": "/usr/bin:/bin", "CARDS_HOME": str(cfg.cards_home), "SHIP_PUSH": "echo push", "SHIP_OPEN": "echo open"}
    r = subprocess.run([str(BIN), "C1", str(tmp_path)], env=env, capture_output=True, text=True)
    assert r.returncode == 1 and "refused" in r.stderr
    run.check_card(cfg, "C1", "check")
    r = subprocess.run([str(BIN), "C1", str(tmp_path)], env=env, capture_output=True, text=True)
    assert r.returncode == 1 and "security" in r.stderr    # one pass is not enough
    run.check_card(cfg, "C1", "security")
    r = subprocess.run([str(BIN), "C1", str(tmp_path)], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "dry-run: PUSH: echo push" in r.stdout and "set SHIP_WAIT" in r.stdout
