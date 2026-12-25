#!/usr/bin/python3
"""Detects Debian security updates for the sealed image and applies snapshot pins for the release.

Compares `packages.txt` from the last released image against Debian's `trixie-security` package
indexes and the Debian Security Tracker. Applies the policy of docs/updates.md:
- Ordinary security updates are bundled at most once every seven days (protects eMMC).
- Critical / high-urgency or actively exploited fixes trigger an immediate build.
- Security builds update only `DEBIAN_SNAPSHOT` in `build/pins.env`. Aludra code stays untouched.

Usage:
    build/release_security.py check --packages <packages.txt> --channels-dir <dir> ...
    build/release_security.py apply-snapshot --pins <build/pins.env> --snapshot <YYYYMMDDTHHMMSSZ>
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import gzip
import json
import lzma
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
UPDATE_DIR = REPO / "build/sealed/rootfs/usr/local/lib/aludra/update"
for extra_path in (str(REPO), str(UPDATE_DIR)):
    if extra_path not in sys.path:
        sys.path.insert(0, extra_path)
import versions  # noqa: E402

from build import release_channels  # noqa: E402

WEEK_SECONDS = 7 * 86400
TIMEOUT_S = 30
MAX_INDEX_BYTES = 16 * 1024 * 1024
MAX_TRACKER_BYTES = 64 * 1024 * 1024
PACKAGES_MIN_FIELDS = 5
SUITE = "trixie"
SECURITY_INDEX_URLS = (
    "https://security.debian.org/debian-security/dists/trixie-security/main/binary-amd64/Packages.xz",
    "https://security.debian.org/debian-security/dists/trixie-security/non-free-firmware/binary-amd64/Packages.xz",
)
TRACKER_URL = "https://security-tracker.debian.org/tracker/data/json"
SNAPSHOT_RE = re.compile(r"^\d{8}T\d{6}Z$")
URGENT_LEVELS = frozenset({"high", "critical", "urgent"})


@dataclasses.dataclass(frozen=True)
class AssessOptions:
    """Optional inputs and overrides for `assess` (used by tests and CLI)."""

    index_paths: tuple[Path, ...] = ()
    tracker_path: Path | None = None
    snapshot: str = ""
    now: float | None = None
    force: bool = False


def compare_debian(first: str, second: str) -> int:
    """Compare full Debian package versions, including optional epoch and Debian revision."""
    e1, rest1 = first.split(":", 1) if ":" in first else ("0", first)
    e2, rest2 = second.split(":", 1) if ":" in second else ("0", second)
    if int(e1) != int(e2):
        return -1 if int(e1) < int(e2) else 1
    u1, r1 = rest1.rsplit("-", 1) if "-" in rest1 else (rest1, "")
    u2, r2 = rest2.rsplit("-", 1) if "-" in rest2 else (rest2, "")
    diff = versions.compare(u1, u2)
    return diff if diff != 0 else versions.compare(r1, r2)


def parse_packages_txt(text: str) -> dict[str, tuple[str, str]]:
    """Parse `packages.txt` into `{binary_pkg: (binary_version, source_pkg)}`."""
    installed: dict[str, tuple[str, str]] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = stripped.split()
        if len(fields) < PACKAGES_MIN_FIELDS or fields[2] != "source":
            raise ValueError(f"unexpected line in packages.txt: {line!r}")
        installed[fields[0]] = (fields[1], fields[3])
    return installed


def parse_security_index(text: str) -> dict[str, tuple[str, str]]:
    """Parse Debian `Packages` stanzas into `{binary_pkg: (highest_version, source_pkg)}`."""
    available: dict[str, tuple[str, str]] = {}
    for stanza in text.split("\n\n"):
        pkg = ver = src = ""
        for line in stanza.splitlines():
            if line.startswith("Package: "):
                pkg = line.split(": ", 1)[1].strip()
            elif line.startswith("Version: "):
                ver = line.split(": ", 1)[1].strip()
            elif line.startswith("Source: "):
                src = line.split(": ", 1)[1].strip().split()[0]
        if not pkg or not ver:
            continue
        source_name = src or pkg
        current = available.get(pkg)
        if current is None or compare_debian(ver, current[0]) > 0:
            available[pkg] = (ver, source_name)
    return available


def decode_index(raw: bytes, hint: str) -> str:
    """Decompress `.xz` or `.gz` package index bytes, or decode plain UTF-8 text."""
    if hint.endswith(".xz") or raw.startswith(b"\xfd7zXZ\x00"):
        return lzma.decompress(raw).decode("utf-8", errors="replace")
    if hint.endswith(".gz") or raw.startswith(b"\x1f\x8b"):
        return gzip.decompress(raw).decode("utf-8", errors="replace")
    return raw.decode("utf-8", errors="replace")


def _fetch_bytes(url: str, limit: int) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are allowed: {url!r}")
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as answer:  # noqa: S310 # https checked
        data = bytes(answer.read(limit + 1))
    if len(data) > limit:
        raise ValueError(f"response from {url} exceeds {limit} bytes")
    return data


def load_security_index(index_paths: tuple[Path, ...]) -> dict[str, tuple[str, str]]:
    """Load `trixie-security` indexes from local files (tests) or Debian mirrors."""
    merged: dict[str, tuple[str, str]] = {}
    sources: list[tuple[str, bytes]] = (
        [(str(path), path.read_bytes()) for path in index_paths]
        if index_paths
        else [(url, _fetch_bytes(url, MAX_INDEX_BYTES)) for url in SECURITY_INDEX_URLS]
    )
    for hint, raw in sources:
        for pkg, info in parse_security_index(decode_index(raw, hint)).items():
            prev = merged.get(pkg)
            if prev is None or compare_debian(info[0], prev[0]) > 0:
                merged[pkg] = info
    return merged


def load_tracker(tracker_path: Path | None) -> dict[str, Any]:
    """Load the Debian Security Tracker JSON from a file or the network."""
    raw = (
        tracker_path.read_bytes()
        if tracker_path is not None
        else _fetch_bytes(TRACKER_URL, MAX_TRACKER_BYTES)
    )
    loaded = json.loads(raw.decode("utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("Debian security tracker did not return an object")
    return loaded


def find_updates(
    installed: dict[str, tuple[str, str]], available: dict[str, tuple[str, str]]
) -> list[dict[str, str]]:
    """Return every installed package that has a newer version in `trixie-security`."""
    updates: list[dict[str, str]] = []
    for pkg in sorted(installed):
        inst_ver, inst_src = installed[pkg]
        cand = available.get(pkg)
        if cand is not None and compare_debian(cand[0], inst_ver) > 0:
            updates.append(
                {
                    "package": pkg,
                    "source": cand[1] or inst_src,
                    "installed": inst_ver,
                    "available": cand[0],
                }
            )
    return updates


def _is_urgent_fix(details: Any, installed: str, available: str) -> bool:
    if not isinstance(details, dict):
        return False
    releases = details.get("releases")
    release = releases.get(SUITE, {}) if isinstance(releases, dict) else {}
    if not isinstance(release, dict):
        return False
    urgency = str(release.get("urgency", "")).lower()
    fixed = str(release.get("fixed_version", ""))
    desc = str(details.get("description", "")).lower()
    exploited = "actively exploited" in desc or "in the wild" in desc
    if not fixed or not (urgency in URGENT_LEVELS or exploited):
        return False
    return compare_debian(installed, fixed) < 0 <= compare_debian(available, fixed)


def find_urgent_cves(updates: list[dict[str, str]], tracker: dict[str, Any]) -> list[str]:
    """Return CVE IDs fixed by `updates` whose urgency is high/critical or marked exploited."""
    urgent: set[str] = set()
    by_source = {item["source"]: item for item in updates}
    for source_name, item in by_source.items():
        cves = tracker.get(source_name)
        if not isinstance(cves, dict):
            continue
        for cve_id, details in cves.items():
            if _is_urgent_fix(details, item["installed"], item["available"]):
                urgent.add(str(cve_id))
    return sorted(urgent)


def next_security_version(channels_dir: Path, now: float) -> str:
    """Choose the next monotonic `<base>-sec<YYYYMMDD>` version above Beta and Stabil.

    Above a stopped one of the same release too: its tag exists, and a device may already run it.
    """
    beta = release_channels.read_json(channels_dir / "beta.json")
    stable = release_channels.read_json(channels_dir / "stable.json")
    current = versions.highest(str(stable.get("version", "")), str(beta.get("version", "")))
    base = release_channels.release_of(current) if current else "1.0"
    state = release_channels.read_json(channels_dir / release_channels.STATE_FILE)
    stopped = str(state.get("stopped_security_version", ""))
    if stopped and release_channels.release_of(stopped) == base:
        current = versions.highest(current, stopped)
    stamp = datetime.datetime.fromtimestamp(int(now), tz=datetime.timezone.utc).strftime("%Y%m%d")
    candidate = f"{base}-sec{stamp}"
    suffix = 2
    while current and versions.compare(candidate, current) <= 0:
        candidate = f"{base}-sec{stamp}.{suffix}"
        suffix += 1
    return candidate


def _decide_build(
    updates: list[dict[str, str]],
    urgent: list[str],
    state: dict[str, Any],
    moment: float,
    force: bool,
) -> tuple[bool, str]:
    if not updates:
        return False, "up_to_date"
    if urgent:
        return True, "urgent_cve"
    if force:
        return True, "forced"
    last_build = state.get("last_security_build_at")
    if not isinstance(last_build, int) or (moment - last_build) >= WEEK_SECONDS:
        return True, "weekly_due"
    return False, "weekly_cadence"


def _only_stopped(updates: list[dict[str, str]], state: dict[str, Any], channels_dir: Path) -> bool:
    """Tell whether the publisher stopped a security update that held all of these already.

    Otherwise the daily run would build the stopped update again, an urgent one the next day.
    A new release that was stopped holds back nothing: stable still needs its security updates.
    """
    stopped = str(state.get("stopped_security_version", ""))
    beta = release_channels.read_json(channels_dir / "beta.json")
    release = release_channels.release_of(str(beta.get("version", "")))
    listed = channels_dir / release_channels.STOPPED_PACKAGES_FILE
    if not stopped or release_channels.release_of(stopped) != release or not listed.is_file():
        return False
    held = parse_packages_txt(listed.read_text(encoding="utf-8"))
    return all(
        item["package"] not in held
        or compare_debian(item["available"], held[item["package"]][0]) <= 0
        for item in updates
    )


def _urgent_for(updates: list[dict[str, str]], tracker_path: Path | None) -> list[str]:
    if not updates:
        return []
    try:
        return find_urgent_cves(updates, load_tracker(tracker_path))
    except (OSError, urllib.error.URLError, ValueError):
        return []


def assess(
    packages_path: Path, channels_dir: Path, options: AssessOptions | None = None
) -> dict[str, Any]:
    """Evaluate security updates, cadence, urgency and Beta->Stabil promotion."""
    opts = options or AssessOptions()
    moment = time.time() if opts.now is None else opts.now
    installed = parse_packages_txt(packages_path.read_text(encoding="utf-8"))
    updates = find_updates(installed, load_security_index(opts.index_paths))
    urgent = _urgent_for(updates, opts.tracker_path)
    state = release_channels.read_json(channels_dir / release_channels.STATE_FILE)
    build, reason = _decide_build(updates, urgent, state, moment, opts.force)
    if build and not opts.force and _only_stopped(updates, state, channels_dir):
        build, reason = False, "stopped"
    promote_ready, promote_reason, _ = release_channels.promote_due(
        channels_dir, auto_security=True, now=moment
    )
    snapshot = opts.snapshot or datetime.datetime.fromtimestamp(
        int(moment), tz=datetime.timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")
    version = next_security_version(channels_dir, moment) if build else ""
    parsed = release_channels.parse_version(version) if version else {}
    has_channel = (channels_dir / "stable.json").is_file() or (channels_dir / "beta.json").is_file()
    return {
        "build_security": build,
        "reason": reason,
        "updates_count": len(updates),
        "urgent_cves": urgent,
        "promote_security": promote_ready,
        "promote_reason": promote_reason,
        "refresh_channels": has_channel,
        "snapshot": snapshot,
        "version": version,
        "tag": parsed.get("tag", ""),
        "bundle_name": parsed.get("bundle_name", ""),
        "install_name": parsed.get("install_name", ""),
        "packages": updates,
    }


def apply_snapshot(pins_path: Path, snapshot: str) -> str:
    """Update only `DEBIAN_SNAPSHOT=` in `build/pins.env` and verify the format."""
    if not SNAPSHOT_RE.fullmatch(snapshot):
        raise ValueError(f"invalid snapshot timestamp: {snapshot!r}")
    lines = pins_path.read_text(encoding="utf-8").splitlines()
    replaced = False
    new_lines: list[str] = []
    for line in lines:
        if line.startswith("DEBIAN_SNAPSHOT="):
            new_lines.append(f"DEBIAN_SNAPSHOT={snapshot}")
            replaced = True
        else:
            new_lines.append(line)
    if not replaced:
        raise ValueError(f"no DEBIAN_SNAPSHOT= line found in {pins_path}")
    release_channels.write_atomic(pins_path, "\n".join(new_lines) + "\n")
    return snapshot


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Assess Debian security updates for Aludra.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_chk = sub.add_parser("check")
    p_chk.add_argument("--packages", type=Path, required=True)
    p_chk.add_argument("--channels-dir", type=Path, required=True)
    p_chk.add_argument("--index", type=Path, action="append", default=[])
    p_chk.add_argument("--tracker", type=Path, default=None)
    p_chk.add_argument("--snapshot", default="")
    p_chk.add_argument("--now", type=float, default=None)
    p_chk.add_argument("--force", action="store_true")
    p_chk.add_argument("--github-output", default="")
    p_pin = sub.add_parser("apply-snapshot")
    p_pin.add_argument("--pins", type=Path, required=True)
    p_pin.add_argument("--snapshot", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the security check or update `build/pins.env`."""
    args = _build_parser().parse_args(argv)
    if args.command == "apply-snapshot":
        applied = apply_snapshot(args.pins, args.snapshot)
        print(json.dumps({"snapshot": applied}))
        return 0
    opts = AssessOptions(tuple(args.index), args.tracker, args.snapshot, args.now, bool(args.force))
    report = assess(args.packages, args.channels_dir, opts)
    outputs = {k: v for k, v in report.items() if k not in ("packages", "urgent_cves")}
    release_channels.write_github_output(args.github_output, outputs)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
