import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
LANES = ROOT / "examples" / "lanes"


def sh(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def world(tmp_path):
    """A toy origin repo (with a private path), a prompt, and a function that writes a config from a lane table."""
    toy = tmp_path / "toy"
    toy.mkdir()
    (toy / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    (toy / "clients").mkdir()
    (toy / "clients" / "notes.txt").write_text("FAKE PRIVATE NOTES\n")
    (toy / ".private-paths").write_text("# private\nclients/\n")
    sh("git", "init", "-q", "-b", "main", cwd=toy)
    sh("git", "config", "user.name", "t", cwd=toy)
    sh("git", "config", "user.email", "t@example.com", cwd=toy)
    sh("git", "add", "-A", cwd=toy)
    sh("git", "commit", "-q", "-m", "toy", cwd=toy)
    origin = tmp_path / "origin.git"
    sh("git", "clone", "-q", "--bare", str(toy), str(origin))
    prompt = tmp_path / "prompt.md"
    prompt.write_text("# card\nadd subtract\n")

    class W:
        pass

    w = W()
    w.tmp, w.origin, w.prompt = tmp_path, origin, prompt

    def write_config(lanes: dict, models: dict, extra_paths: str = "", defaults: str = "") -> Path:
        t = [f'[paths]\ncards_home = "{tmp_path}/cards"\nledger = "{tmp_path}/ledger.jsonl"\n{extra_paths}\n',
             '[git]\nuser_name = "t"\nuser_email = "t@example.com"\n',
             f"[defaults]\nattempts = 1\nfirst_output_timeout_seconds = 1\n{defaults}\n"]
        for name, (cat, cmd, extra) in lanes.items():
            t.append(f'[lanes.{name}]\ncategory = "{cat}"\ncommand = {cmd!r}\n{extra}\n'.replace("'", '"'))
        for name, (fam, tier, ls, retains, trains) in models.items():
            body = f'family = "{fam}"\ntier = "{tier}"\nlanes = {ls!r}\n'.replace("'", '"')
            if retains is not None:
                body += f"retains = {str(retains).lower()}\n"
            if trains is not None:
                body += f"trains = {str(trains).lower()}\n"
            t.append(f'[models."{name}"]\n{body}')
        p = tmp_path / "agent-team.toml"
        p.write_text("\n".join(t))
        return p

    w.write_config = write_config
    w.echo = ["bash", str(LANES / "echo-lane.sh"), "{model}", "{prompt_file}"]
    w.dead = ["bash", str(LANES / "exhausted-lane.sh")]
    w.silent = ["bash", str(LANES / "silent-lane.sh")]
    w.reviewer = ["bash", str(LANES / "reviewer-lane.sh")]
    return w
