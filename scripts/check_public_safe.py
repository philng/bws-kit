#!/usr/bin/env python3
"""Fail if anything secret or identifying is tracked in git.

This repo is public. Run by `mise run check` (and CI):
  * secret and credential files must be untracked (.env, bws.env, state, keys)
  * no real MAC addresses (only placeholders like aa:bb:cc:...)
  * no literal passwords, Bitwarden access tokens, OAuth tokens or private keys
  * no personal names: your git email (unless it's a GitHub noreply address),
    and every line of the gitignored file .public-safe-names (one name per
    line: SSIDs, host names, Drive folders...). Both only exist locally, so
    CI skips this part.
"""
import os
import re
import subprocess
import sys

FORBIDDEN_FILES = re.compile(r"(^|/)(bws\.env|\.env(\.(?!example$)[^/]+)?|[^/]*\.tfstate(\..*)?|[^/]*\.(pem|key)|id_(rsa|ed25519|ecdsa)"
                             r"|rclone\.conf|\.public-safe-names)$")
MAC = re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I)
MAC_OK = re.compile(r"^(aa[:-]bb[:-]cc|00[:-]00[:-]00)", re.I)
SECRET = [
    (re.compile(r'\b(passphrase|password|api_key|client_secret)\s*[=:]\s*"(?!REDACTED|<)[^"$\s{]{6,}"', re.I),
     "literal secret value"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(r"\b0\.[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.[A-Za-z0-9]{20,}"),
     "Bitwarden access token"),
    (re.compile(r'"(access|refresh)_token"\s*:\s*"(?!ya29\.fake|1//fake)[^"]{20,}"'), "OAuth token"),
    (re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{20,}"), "Google OAuth client secret"),
]
SKIP_NAME_FILES = re.compile(r"^wordlists/")  # dictionary words


def private_names(names_file=".public-safe-names"):
    names = set()
    try:
        with open(names_file, encoding="utf-8") as f:
            names |= {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}
    except OSError:
        pass
    email = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True).stdout.strip()
    if email and not email.endswith("@users.noreply.github.com"):
        names.add(email)
    return {n for n in names if len(n) >= 4}


def problems_in(path, text, name_rx):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for m in MAC.finditer(line):
            if not MAC_OK.match(m.group(0)):
                out.append(f"{path}:{n}: real-looking MAC address {m.group(0)}")
        if name_rx and not SKIP_NAME_FILES.search(path) and (hit := name_rx.search(line)):
            out.append(f"{path}:{n}: private name ({hit.group(1)}): use a placeholder")
        for rx, what in SECRET:
            if rx.search(line):
                out.append(f"{path}:{n}: {what}")
    return out


def main():
    files = [f for f in subprocess.run(["git", "ls-files", "-z"], capture_output=True, text=True,
                                       check=True).stdout.split("\0") if f]
    names = private_names()
    name_rx = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, sorted(names))) + r")(?![A-Za-z0-9])",
                         re.I) if names else None
    problems = []
    for f in files:
        if FORBIDDEN_FILES.search(f):
            problems.append(f"{f}: secret or private file must not be committed (gitignore it)")
            continue
        try:
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        problems += problems_in(f, text, name_rx)
    for p in problems:
        print(p)
    print(f"public-safety check: {len(problems)} problem(s) in {len(files)} tracked files")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
