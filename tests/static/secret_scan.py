"""Searches the files of the project for keys, passwords, tokens and personal traces.

A simple search for typical shapes, not a replacement for care: it cannot know that a
street name or a photo is private. service/tests/test_secret_scan.py tries every pattern
with an example it has to find and one it has to leave alone.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.static.files import REPO, tracked_files

PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "SSH public key": re.compile(
        r"\b(?:ssh-(?:rsa|ed25519|dss)|ecdsa-sha2-nistp\d+|sk-(?:ssh-ed25519|ecdsa-sha2-nistp256)"
        r"@openssh\.com) AAAA[0-9A-Za-z+/]{40,}"
    ),
    "Wi-Fi key (psk)": re.compile(r"""\bpsk\s*=\s*(?:[0-9a-fA-F]{64}\b|"[^"\s%$]{8,63}")"""),
    # The line of aludra-wifi.txt (card-template/README.md) with a password of one word. The
    # documents show the line with words that describe it ("password=Passwort des Netzes").
    # "passwort=" is the key of wlan.txt, the file of earlier versions.
    "Wi-Fi password (aludra-wifi.txt)": re.compile(r"^passwor[dt]=\S{8,}$"),
    "GitHub token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"),
    "AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "API secret key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "token in an address": re.compile(r"[?&](?:token|apikey|api_key|key)=[A-Za-z0-9_-]{16,}"),
    "key or password in an assignment": re.compile(
        r"""(?i)\b(?:api[_-]?key|token|secret|schluessel|passwor[dt])["']?\s*[:=]\s*"""
        r"""["'][A-Za-z0-9+/_-]{20,}["']"""
    ),
    # A home folder of a computer: names the person whose machine it is.
    "home folder of a computer": re.compile(r"/Users/(?!Shared\b)[A-Za-z0-9._-]+"),
    "e-mail address": re.compile(
        r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b"
    ),
}
# Addresses that are no one's: reserved names (RFC 2606, RFC 6762) and units of systemd.
NOBODYS_DOMAINS = re.compile(
    r"(?:^|\.)(?:example(?:\.(?:org|com|net))?|invalid|local|localhost|test|service|target)$"
)
# Third-party files that have to stay as they are. They name their authors.
KEPT_AS_THEY_ARE = (
    "rootfs/usr/local/share/aludra/fonts/Inter-LICENSE.txt",
    "rootfs/usr/local/share/aludra/fonts/NotoSansArabic-LICENSE.txt",
    "website/assets/font/Inter-LICENSE.txt",
    "website/assets/font/NotoSansArabic-LICENSE.txt",
)
# Files that must never be part of the project, whatever they contain.
FORBIDDEN_NAMES = {
    "aludra-wifi.txt": "holds the Wi-Fi password",
    "wlan.txt": "holds the Wi-Fi password (old name)",
    "secrets.json": "holds the Wi-Fi passwords and keys of a frame",
    "paired-devices.json": "holds the paired devices of a frame",
    "authorized_keys": "names who may log in",
    "id_rsa": "private key",
    "id_ecdsa": "private key",
    "id_ed25519": "private key",
    "id_dsa": "private key",
    ".env": "holds keys of a developer",
}


def _found(kind: str, match: re.Match[str]) -> bool:
    """Tell whether a match is a find (an address of nobody's is not)."""
    return kind != "e-mail address" or not NOBODYS_DOMAINS.search(match.group(1).lower())


def scan_text(path: str, text: str) -> list[str]:
    """Return a message for every line of `text` that looks like it holds a secret."""
    kinds = {
        kind: pattern
        for kind, pattern in PATTERNS.items()
        if not (kind == "e-mail address" and path in KEPT_AS_THEY_ARE)
    }
    return [
        f"{path}:{number}: looks like a {kind}"
        for number, line in enumerate(text.splitlines(), start=1)
        for kind, pattern in kinds.items()
        if any(_found(kind, match) for match in pattern.finditer(line))
    ]


def check_secrets(files: list[str]) -> list[str]:
    """Return a message for every suspicious line and every forbidden file."""
    messages = []
    tracked = tracked_files()
    for path in files:
        reason = FORBIDDEN_NAMES.get(Path(path).name)
        if reason:
            where = "is in the git index" if path in tracked else "is not ignored by git"
            messages.append(f"{path}: {where} ({reason})")
            continue
        try:
            messages += scan_text(path, (REPO / path).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue  # binary files (fonts, pictures) hold no text to search
    return messages
