"""The gate is tested with positive controls built at runtime, so no tracked file contains what the gate forbids."""
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import safety_gate as g  # noqa: E402

# One control per secret pattern. Built from pieces so this file is itself clean.
SAMPLES = {
    "private key block": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "aws access key": "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "github token": "gh" + "p_" + "a" * 36,
    "api key (sk- style)": "sk" + "-" + "a1" * 12,
    "chat token": "xo" + "xb-" + "1234567890-abcdef",
    "bearer token": "Authorization: Bear" + "er " + "abcdef0123456789abcdef0123",
    "jwt": "ey" + "J" + "a" * 12 + ".ey" + "J" + "b" * 12 + "." + "c" * 12,
    "credential assignment": 'api_' + 'key = "' + "Zz9" * 8 + '"',
}


def repo(tmp_path, files: dict, commit=False, deny=None):
    for name, text in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    if deny:
        (tmp_path / "scripts").mkdir(exist_ok=True)
        (tmp_path / "scripts" / "denylist.sha256").write_text("".join(hashlib.sha256(w.encode()).hexdigest() + "\n" for w in deny))
    if commit:
        subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", commit], cwd=tmp_path, check=True)
    return tmp_path


def test_every_secret_pattern_has_a_control():
    assert set(SAMPLES) == set(g.SECRET_RES)   # a new pattern cannot be added without a positive control


@pytest.mark.parametrize("kind", sorted(SAMPLES))
def test_each_secret_pattern_fires(tmp_path, kind):
    r = repo(tmp_path, {"a.txt": "x\n" + SAMPLES[kind] + "\n"})
    found = g.run_gate(r, history=False)
    assert any(kind in f for f in found), found
    assert not any(SAMPLES[kind] in f for f in found)   # findings never echo the secret


def test_network_identity_and_paths_and_email_fire(tmp_path):
    text = "\n".join([".".join(["10", "20", "0", "5"]), "box." + "tail1234" + ".ts" + ".net", "/ro" + "ot/x", "me@" + "gmail" + ".com"])
    found = g.run_gate(repo(tmp_path, {"a.txt": text}), history=False)
    for kind in ("ip address", "mesh-VPN hostname", "home-directory path", "email address"):
        assert any(kind in f for f in found), (kind, found)


def test_documentation_addresses_and_placeholder_emails_pass(tmp_path):
    text = "127.0.0.1 192.0.2.7 0.0.0.0 you@example.com a@localhost\nversion 1.2.3\n"
    assert g.run_gate(repo(tmp_path, {"a.txt": text}), history=False) == []


def test_hashed_private_name_fires_in_content_and_in_path(tmp_path):
    r = repo(tmp_path, {"zorblax-notes.txt": "hello\n", "b.txt": "about the Zorblax's project\n"}, deny=["zorblax"])
    found = g.run_gate(r, history=False)
    assert any("path zorblax-notes.txt" in f for f in found) and any("b.txt:1" in f for f in found)


def test_local_plain_list_matches_inside_longer_words(tmp_path):
    r = repo(tmp_path, {"a.txt": "see zorblaxoutreach\n"})
    d = tmp_path / "deny.txt"
    d.write_text("zorblax\n")
    assert g.run_gate(r, history=False, extra_denylists=[d])


def test_a_leak_removed_in_a_later_commit_is_still_found_in_history(tmp_path):
    r = repo(tmp_path, {"a.txt": SAMPLES["github token"] + "\n"}, commit="add")
    (r / "a.txt").write_text("clean\n")
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qam", "scrub"], cwd=r, check=True)
    assert g.run_gate(r, history=False) == []
    assert any("history" in f for f in g.run_gate(r, history=True))


def test_a_leak_in_a_commit_message_is_found(tmp_path):
    r = repo(tmp_path, {"a.txt": "ok\n"}, commit="host at " + ".".join(["8", "8", "4", "4"]))
    assert any("message" in f for f in g.run_gate(r, history=True))


def test_gitignored_files_are_not_scanned_but_untracked_ones_are(tmp_path):
    r = repo(tmp_path, {".gitignore": "ignored.txt\n", "ignored.txt": SAMPLES["jwt"], "new.txt": SAMPLES["jwt"]})
    found = g.run_gate(r, history=False)
    assert any("new.txt" in f for f in found) and not any("ignored.txt" in f for f in found)


def test_the_real_tree_and_its_history_are_clean():
    found = g.run_gate(ROOT, history=True)
    assert found == [], "\n".join(found)
