#!/usr/bin/env python3
"""safety_gate: refuse to publish a tree that holds a secret, a network identity, a private name or a personal path.

  python3 scripts/safety_gate.py [--root DIR] [--no-history] [--denylist FILE ...]

Scans, in the git repo at --root (tracked and untracked-but-not-ignored files, so it works before the first commit):
  - every file's path and content;
  - every commit message and every added line in all history (a leak in an early commit that a later one removes
    is still published).
Checks, all generic (this file names no private word):
  - secret shapes (private keys, cloud/forge/chat tokens, long key=value credentials, JWTs); gitleaks too when installed;
  - IPv4 addresses (loopback and documentation ranges excepted), mesh-VPN hostnames, a home-directory path;
  - email addresses (placeholder domains excepted);
  - private names: scripts/denylist.sha256 holds SHA-256 hashes of lowercase word tokens, so the list itself leaks
    nothing readable; an optional gitignored safety-denylist.local holds plain words (also matched inside longer words).
Exit 0 clean, 1 findings (each printed as path:line: kind, never the secret itself).
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME_DIR = "/ro" + "ot/"        # built in two pieces so this file does not contain the thing it forbids
ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "example.invalid", "localhost", "users.noreply.github.com"}

SECRET_RES = {
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "aws access key": re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github token": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"),
    "api key (sk- style)": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "chat token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "bearer token": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{24,}"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "credential assignment": re.compile(r"""(?i)\b(api[_-]?key|secret|token|passw(or)?d)\b["']?\s*[:=]\s*["'][A-Za-z0-9+/_=-]{16,}["']"""),
}
IPV4 = re.compile(r"(?<![\w.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?![\w.]*\w)")
MESHNAME = re.compile(r"(?i)[\w-]+\.ts\.net\b|\.ts\.net\b")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)")
WORD = re.compile(r"[a-z0-9]+")
SAFE_NETS = [ipaddress.ip_network(n) for n in ("127.0.0.0/8", "0.0.0.0/32", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]


def load_hashes(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    return {l.split("#")[0].strip() for l in path.read_text().splitlines() if l.split("#")[0].strip()}


def load_plain(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [l.strip().lower() for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")]


def sha(word: str) -> str:
    return hashlib.sha256(word.encode()).hexdigest()


def scan_text(label: str, text: str, hashes: set[str], plain: list[str]) -> list[str]:
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        where = f"{label}:{n}"
        for kind, rx in SECRET_RES.items():
            if rx.search(line):
                found.append(f"{where}: secret ({kind})")
        for m in IPV4.finditer(line):
            try:
                ip = ipaddress.ip_address(m.group(1))
            except ValueError:
                continue   # 999.1.1.1 or a version string is not an address
            if not any(ip in net for net in SAFE_NETS):
                found.append(f"{where}: ip address")
        if MESHNAME.search(line):
            found.append(f"{where}: mesh-VPN hostname")
        if HOME_DIR in line:
            found.append(f"{where}: home-directory path")
        for m in EMAIL.finditer(line):
            if m.group(1).lower() not in ALLOWED_EMAIL_DOMAINS:
                found.append(f"{where}: email address")
        low = line.lower()
        if hashes and any(sha(w) in hashes for w in WORD.findall(low)):
            found.append(f"{where}: private name (hashed list)")
        if any(p in low for p in plain):
            found.append(f"{where}: private name (local list)")
    return found


def git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else ""


def tree_files(root: Path) -> list[str]:
    out = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return [p for p in out.split("\0") if p]


def run_gate(root: Path, history: bool = True, extra_denylists: list[Path] | None = None) -> list[str]:
    hashes = load_hashes(root / "scripts" / "denylist.sha256")
    plain = load_plain(root / "safety-denylist.local")
    for d in extra_denylists or []:
        plain += load_plain(d)
    found: list[str] = []
    for rel in tree_files(root):
        found += scan_text(f"path {rel}", rel, hashes, plain)
        p = root / rel
        if not p.is_file():
            continue
        data = p.read_bytes()
        if b"\0" in data[:4096]:
            found.append(f"{rel}: binary file (not scanned; remove it or justify it)")
            continue
        found += scan_text(rel, data.decode("utf-8", "replace"), hashes, plain)
    if history and git(root, "rev-parse", "--verify", "-q", "HEAD").strip():
        # commit messages (author metadata is not scanned: git requires one) and every added line in every commit
        log = git(root, "log", "--all", "--format=@@COMMIT %h%n%B", "-p", "--no-color", "--no-ext-diff")
        commit = "?"
        for line in log.splitlines():
            if line.startswith("@@COMMIT "):
                commit = line.split()[1]
            elif line.startswith("+") and not line.startswith("+++"):
                found += scan_text(f"history {commit}", line[1:], hashes, plain)
            elif not line.startswith(("-", " ", "diff ", "index ", "---", "new file", "deleted file", "@@", "similarity", "rename", "old mode", "new mode", "Binary")):
                found += scan_text(f"history {commit} message", line, hashes, plain)
    if shutil.which("gitleaks"):
        r = subprocess.run(["gitleaks", "detect", "--no-banner", "--redact", "--source", str(root)], capture_output=True, text=True)
        if r.returncode:
            found.append("gitleaks: findings (run gitleaks detect --redact for detail)")
    return sorted(set(found))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--no-history", action="store_true")
    ap.add_argument("--denylist", action="append", default=[], type=Path)
    a = ap.parse_args(argv)
    root = Path(a.root)
    files = tree_files(root)
    found = run_gate(root, not a.no_history, a.denylist)
    engine = "regex + hashed names" + (" + gitleaks" if shutil.which("gitleaks") else " (gitleaks not installed)")
    for f in found:
        print(f)
    print(f"safety gate: {len(files)} files, history={'no' if a.no_history else 'yes'}, {engine}: "
          f"{'FAIL, ' + str(len(found)) + ' finding(s)' if found else 'CLEAN'}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
