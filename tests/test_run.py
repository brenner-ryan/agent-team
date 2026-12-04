import json
import subprocess

import pytest

from agent_team import config, ledger, prep, run
from agent_team.config import ConfigError

NO, YES = False, True


def mkcfg(world, lanes_, models, **kw):
    cfg = config.load(str(world.write_config(lanes_, models, **kw)))
    return cfg


def kinds(cfg):
    return [r["kind"] for r in ledger.rows(cfg.ledger)]


def test_a_refused_lane_falls_through_to_the_next_and_the_ledger_shows_it(world):
    cfg = mkcfg(world, {"dead": ("free", world.dead, ""), "ok": ("free", world.echo, "")},
                {"m": ("a", "free-draft", ["dead", "ok"], YES, YES)})
    ws = prep.prep(cfg, str(world.origin), "main", "T1", world.prompt)
    row = run.run_card(cfg, "T1")
    assert (row["status"], row["lane"], row["commits"]) == ("ran", "ok", 1)
    rs = ledger.rows(cfg.ledger)
    out = [r for r in rs if r["kind"] == "lane-out"]
    assert out and out[0]["lane"] == "dead" and "402" in out[0]["reason"]
    assert [r["outcome"] for r in rs if r["kind"] == "lane-run"] == ["out", "exit-0"]
    assert rs[-1]["kind"] == "finished"
    note = subprocess.run(["git", "-C", str(ws), "notes", "--ref=agents", "show", "HEAD"], capture_output=True, text=True).stdout
    assert "lane=ok" in note and "model=m" in note


def test_every_lane_out_means_the_card_waits_not_fails(world):
    cfg = mkcfg(world, {"dead": ("free", world.dead, "")}, {"m": ("a", "free-draft", ["dead"], YES, YES)})
    prep.prep(cfg, str(world.origin), "main", "T2", world.prompt)
    row = run.run_card(cfg, "T2")
    assert (row["status"], row["lane"]) == ("waiting", "none")
    # the out lane stays out on the next run (its window has not passed): no lane is even tried
    assert run.run_card(cfg, "T2")["status"] == "waiting"
    assert kinds(cfg).count("lane-out") == 1


def test_a_silent_lane_is_killed_by_the_watchdog(world):
    cfg = mkcfg(world, {"hang": ("free", world.silent, "")}, {"m": ("a", "free-draft", ["hang"], YES, YES)})
    prep.prep(cfg, str(world.origin), "main", "T3", world.prompt)
    row = run.run_card(cfg, "T3")
    assert row["seconds"] < 10
    assert "no output" in (cfg.cards_home / "T3.log").read_text() or "silent" in (cfg.cards_home / "T3.log").read_text()


def test_private_paths_are_not_on_disk_and_a_commit_cannot_delete_them(world):
    cfg = mkcfg(world, {"ok": ("free", world.echo, "")}, {"m": ("a", "free-draft", ["ok"], YES, YES)})
    ws = prep.prep(cfg, str(world.origin), "main", "T4", world.prompt)
    assert not (ws / "clients").exists() and (ws / "calc.py").exists()
    run.run_card(cfg, "T4")
    # the worker tries the destructive thing: stage everything, including deletions
    subprocess.run(["git", "-C", str(ws), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(ws), "commit", "-q", "--allow-empty", "-m", "sweep"], check=True, capture_output=True)
    tree = subprocess.run(["git", "-C", str(ws), "ls-tree", "-r", "--name-only", "HEAD"], capture_output=True, text=True).stdout
    assert "clients/notes.txt" in tree


def test_keep_private_restricts_the_run_to_no_retain_no_train_models(world):
    cfg = mkcfg(world, {"free": ("free", world.echo, ""), "sub": ("subscription", world.echo, "")},
                {"dirty": ("a", "free-draft", ["free"], YES, YES), "clean": ("b", "mid", ["sub"], NO, NO)})
    ws = prep.prep(cfg, str(world.origin), "main", "T5", world.prompt, keep_private=True)
    assert (ws / "clients" / "notes.txt").exists()
    row = run.run_card(cfg, "T5")
    assert (row["lane"], row["model"]) == ("sub", "clean")
    # and with only the dirty model available the card waits instead of leaking
    cfg2 = mkcfg(world, {"free": ("free", world.echo, "")}, {"dirty": ("a", "free-draft", ["free"], YES, YES)})
    prep.prep(cfg2, str(world.origin), "main", "T6", world.prompt, keep_private=True)
    assert run.run_card(cfg2, "T6")["status"] == "waiting"


def test_card_lanes_file_narrows_the_allowed_lanes(world):
    cfg = mkcfg(world, {"a": ("free", world.echo, ""), "b": ("subscription", world.echo, "")},
                {"m": ("x", "free-draft", ["a", "b"], YES, YES)})
    ws = prep.prep(cfg, str(world.origin), "main", "T7", world.prompt)
    (ws / ".card-lanes").write_text("b\n")
    assert run.run_card(cfg, "T7")["lane"] == "b"


def test_the_worker_has_no_push_remote(world):
    cfg = mkcfg(world, {"a": ("free", world.echo, "")}, {"m": ("x", "free-draft", ["a"], YES, YES)})
    ws = prep.prep(cfg, str(world.origin), "main", "T8", world.prompt)
    r = subprocess.run(["git", "-C", str(ws), "push", "origin", "HEAD"], capture_output=True, text=True)
    assert r.returncode != 0


def test_prompts_dir_guard_refuses_files_outside_and_symlinks(world):
    pd = world.tmp / "prompts"
    pd.mkdir()
    (pd / "ok.md").write_text("card")
    (pd / "link.md").symlink_to(world.prompt)
    secret = world.tmp / "elsewhere.md"
    secret.write_text("not a prompt")
    cfg = mkcfg(world, {"a": ("free", world.echo, "")}, {"m": ("x", "free-draft", ["a"], YES, YES)},
                extra_paths=f'prompts_dir = "{pd}"')
    prep.prep(cfg, str(world.origin), "main", "T9", pd / "ok.md")
    for bad in (secret, pd / "link.md"):
        with pytest.raises(ConfigError):
            prep.prep(cfg, str(world.origin), "main", "T9", bad)


def test_bad_ids_are_refused(world):
    cfg = mkcfg(world, {"a": ("free", world.echo, "")}, {"m": ("x", "free-draft", ["a"], YES, YES)})
    for card in ("../x", "a b", ""):
        with pytest.raises(ConfigError):
            prep.prep(cfg, str(world.origin), "main", card, world.prompt)


def test_ledger_kinds_written_by_the_code_are_all_documented():
    """Producer set vs policy table: a new ledger row kind cannot ship without a line in docs/ledger.md."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    produced = set()
    for f in (root / "agent_team").glob("*.py"):
        produced |= set(re.findall(r'"kind":\s*"([a-z-]+)"', f.read_text()))
    documented = set(re.findall(r"^\|\s*`([a-z-]+)`\s*\|", (root / "docs" / "ledger.md").read_text(), re.M))
    assert produced and produced <= documented, produced - documented
