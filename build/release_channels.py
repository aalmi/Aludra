#!/usr/bin/python3
"""Channel pointers, promotion, expiry refresh and release notes of the release.

Manages the JSON files devices read in update/check.py (`beta.json`, `stable.json`), plus
`channel-state.json` (which remembers when a security update entered Beta so the daily workflow can
promote it to Stabil after three days when Stabil holds the same release, and when the last
security build ran so ordinary Debian security fixes are bundled at most once a week).

Usage:
    build/release_channels.py tag-version <tag-or-version> [--github-output <file>]
    build/release_channels.py write-beta --channels-dir <dir> --version <ver> --url <url> ...
    build/release_channels.py promote --channels-dir <dir> [--version <ver>] [--auto-security] ...
    build/release_channels.py refresh --channels-dir <dir> [--now <epoch>]
    build/release_channels.py stop --channels-dir <dir> [--now <epoch>]
    build/release_channels.py notes --version <ver> --tag <tag> --repo <owner/repo> ...
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
UPDATE_DIR = REPO / "build/sealed/rootfs/usr/local/lib/aludra/update"
if str(UPDATE_DIR) not in sys.path:
    sys.path.insert(0, str(UPDATE_DIR))
import versions  # noqa: E402

CHANNEL_LIFETIME_DAYS = 30
AUTO_PROMOTE_DAYS = 3
DAY_SECONDS = 86400
# Git tags cannot contain `~`: map `-beta<n>`, `-rc<n>`, `-alpha<n>` to `~beta<n>` etc.
PRERELEASE_TAG = re.compile(r"-(alpha|beta|rc)([0-9][0-9A-Za-z.]*)$")
STATE_FILE = "channel-state.json"
# The package list of the released system, and the one of the last security update that was stopped
# (its version is `stopped_security_version` in the state, a new release on Beta leaves both).
PACKAGES_FILE = "packages.txt"
STOPPED_PACKAGES_FILE = "stopped-packages.txt"
# What a security update adds to the version of the release it continues.
SEC_SUFFIX_RE = re.compile(r"-sec\d+(?:\.\d+)?$")


@dataclasses.dataclass(frozen=True)
class BetaOffer:
    """Parameters of a release published to the Beta channel."""

    version: str
    url: str
    security: bool = False
    notes: tuple[str, ...] = ()
    min_version: str = ""


def format_utc(epoch: float) -> str:
    """Format Unix seconds as UTC ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ`)."""
    dt = datetime.datetime.fromtimestamp(int(epoch), tz=datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def write_atomic(path: Path, text: str) -> None:
    """Write UTF-8 text atomically via a sibling temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    with fresh.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    fresh.replace(path)


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object from `path`, returning `{}` when missing."""
    if not path.is_file():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"{path} does not hold a JSON object")
    return loaded


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write a JSON object formatted cleanly and atomically."""
    write_atomic(path, json.dumps(data, indent=2, sort_keys=True) + "\n")


def parse_version(raw: str) -> dict[str, str]:
    """Turn a Git tag (`v1.4-beta1`) or Debian version (`1.4~beta1`) into canonical metadata."""
    cleaned = raw.strip()
    if cleaned.startswith("refs/tags/"):
        cleaned = cleaned[len("refs/tags/") :]
    if cleaned.startswith("v") and len(cleaned) > 1 and cleaned[1].isdigit():
        cleaned = cleaned[1:]
    version = PRERELEASE_TAG.sub(r"~\1\2", cleaned)
    if not version or not version[0].isdigit() or not versions.valid(version):
        raise ValueError(f"not a usable release version: {raw!r}")
    asset_version = version.replace("~", "-").replace("+", "-")
    tag = f"v{asset_version}"
    return {
        "version": version,
        "tag": tag,
        "asset_version": asset_version,
        "bundle_name": f"aludra-{asset_version}.raucb",
        "install_name": f"aludra-install-{asset_version}.img.xz",
    }


def write_github_output(path: str, values: dict[str, Any]) -> None:
    """Append `key=value` pairs to a GitHub Actions output file."""
    if not path:
        return
    with Path(path).open("a", encoding="utf-8") as handle:
        for key, value in values.items():
            text = str(value).lower() if isinstance(value, bool) else str(value)
            handle.write(f"{key}={text}\n")


def _check_not_older(version: str, existing: dict[str, Any], label: str) -> None:
    previous = existing.get("version")
    if (
        isinstance(previous, str)
        and versions.valid(previous)
        and versions.compare(version, previous) < 0
    ):
        raise ValueError(f"version {version} is older than current {label} ({previous})")


def _next_min_version(requested: str, existing: list[dict[str, Any]], version: str) -> str:
    candidates = [requested] if requested else []
    for channel in existing:
        current = channel.get("min_version")
        if isinstance(current, str) and current:
            candidates.append(current)
    floor = versions.highest(*candidates)
    if floor and versions.compare(floor, version) > 0:
        raise ValueError(f"min_version {floor} is newer than release version {version}")
    return floor


def write_beta(channels_dir: Path, offer: BetaOffer, *, now: float | None = None) -> dict[str, Any]:
    """Write `beta.json` and update `channel-state.json`."""
    moment = time.time() if now is None else now
    if not versions.valid(offer.version):
        raise ValueError(f"invalid version: {offer.version!r}")
    if not offer.url.startswith(("https://", "http://")):
        raise ValueError(f"bundle url must be http(s): {offer.url!r}")
    beta = read_json(channels_dir / "beta.json")
    stable = read_json(channels_dir / "stable.json")
    _check_not_older(offer.version, beta, "beta")
    _check_not_older(offer.version, stable, "stable")
    floor = _next_min_version(offer.min_version, [beta, stable], offer.version)
    notes = (
        list(offer.notes) if offer.notes else (["update.notes.security"] if offer.security else [])
    )
    pointer = {
        "version": offer.version,
        "url": offer.url,
        "security": offer.security,
        "notes": notes,
        "min_version": floor,
        "expires": format_utc(moment + CHANNEL_LIFETIME_DAYS * DAY_SECONDS),
    }
    write_json(channels_dir / "beta.json", pointer)
    state = read_json(channels_dir / STATE_FILE)
    state.update(
        {
            "beta_version": offer.version,
            "beta_security": offer.security,
            "beta_published_at": int(moment),
            "stopped_version": "",
        }
    )
    if offer.security:
        state["last_security_build_at"] = int(moment)
    write_json(channels_dir / STATE_FILE, state)
    return pointer


def release_of(version: str) -> str:
    """Return the version of the release a security update continues, or the version itself."""
    return SEC_SUFFIX_RE.sub("", version)


def _auto_security_reason(state: dict[str, Any], version: str, stable: str, now: float) -> str:
    if not state.get("beta_security") or state.get("beta_version") != version:
        return "not_auto_security"
    # The update of a release that is on Beta only would bring its new features to Stabil too.
    if release_of(version) != release_of(stable):
        return "release_not_on_stable"
    if state.get("stopped_version") == version:
        return "stopped"
    published = state.get("beta_published_at")
    if not isinstance(published, int) or now - published < AUTO_PROMOTE_DAYS * DAY_SECONDS:
        return "waiting_three_days"
    return "auto_security_due"


def promote_due(
    channels_dir: Path, *, auto_security: bool, now: float
) -> tuple[bool, str, dict[str, Any]]:
    """Return whether Beta can be promoted to Stabil, a reason, and the Beta pointer."""
    beta = read_json(channels_dir / "beta.json")
    if not beta:
        return False, "no_beta", {}
    version = str(beta.get("version", ""))
    stable = str(read_json(channels_dir / "stable.json").get("version", ""))
    if stable == version:
        return False, "already_stable", beta
    if not auto_security:
        return True, "manual", beta
    reason = _auto_security_reason(read_json(channels_dir / STATE_FILE), version, stable, now)
    return reason == "auto_security_due", reason, beta


def promote(
    channels_dir: Path,
    *,
    expected_version: str = "",
    auto_security: bool = False,
    now: float | None = None,
) -> dict[str, Any]:
    """Promote `beta.json` to `stable.json` and refresh `expires` on both channels."""
    moment = time.time() if now is None else now
    eligible, reason, beta = promote_due(channels_dir, auto_security=auto_security, now=moment)
    if not eligible:
        return {"promoted": False, "reason": reason, "version": str(beta.get("version", ""))}
    version = str(beta["version"])
    if expected_version and version != expected_version:
        raise ValueError(f"beta holds {version}, requested {expected_version}")
    _check_not_older(version, read_json(channels_dir / "stable.json"), "stable")
    expires = format_utc(moment + CHANNEL_LIFETIME_DAYS * DAY_SECONDS)
    promoted = dict(beta, expires=expires)
    write_json(channels_dir / "stable.json", promoted)
    write_json(channels_dir / "beta.json", promoted)
    state = read_json(channels_dir / STATE_FILE)
    state["stable_version"] = version
    state["stable_promoted_at"] = int(moment)
    write_json(channels_dir / STATE_FILE, state)
    return {"promoted": True, "reason": reason, "version": version}


def refresh_channels(channels_dir: Path, *, now: float | None = None) -> list[str]:
    """Extend `expires` to now + 30 days on every existing channel file."""
    moment = time.time() if now is None else now
    expires = format_utc(moment + CHANNEL_LIFETIME_DAYS * DAY_SECONDS)
    refreshed: list[str] = []
    for name in ("stable.json", "beta.json"):
        path = channels_dir / name
        if not path.is_file():
            continue
        data = read_json(path)
        data["expires"] = expires
        write_json(path, data)
        refreshed.append(name)
    return refreshed


def stop_beta(channels_dir: Path, *, now: float | None = None) -> dict[str, Any]:
    """Stop a pending Beta rollout and fall back `beta.json` to `stable.json` when present.

    The package list of a stopped security update is set aside. The workflow puts the one of the
    release Beta falls back to in its place (release_github.sh, released-packages).
    """
    moment = time.time() if now is None else now
    beta = read_json(channels_dir / "beta.json")
    stable = read_json(channels_dir / "stable.json")
    stopped = str(beta.get("version", ""))
    if stable and stopped == stable.get("version"):
        return {"stopped_version": "", "reverted_to": stopped}  # nothing waits on Beta
    state = read_json(channels_dir / STATE_FILE)
    state["stopped_version"] = stopped
    state["beta_security"] = False
    packages = channels_dir / PACKAGES_FILE
    if release_of(stopped) != stopped:
        state["stopped_security_version"] = stopped
        if packages.is_file():
            packages.replace(channels_dir / STOPPED_PACKAGES_FILE)
    write_json(channels_dir / STATE_FILE, state)
    if stable:
        stable["expires"] = format_utc(moment + CHANNEL_LIFETIME_DAYS * DAY_SECONDS)
        write_json(channels_dir / "beta.json", stable)
    return {"stopped_version": stopped, "reverted_to": str(stable.get("version", ""))}


# The text of the notes of every release, with {version}, {kind}, {tag}, {asset} and {base}.
NOTES_TEMPLATE = REPO / "build/release-notes.md.in"


def release_notes(version: str, tag: str, repo: str, *, security: bool = False) -> str:
    """Build release notes covering licences, Debian sources and the developer option."""
    kind = "Automatic Debian security update" if security else "Aludra release"
    base = f"https://github.com/{repo}" if repo else "the project repository"
    asset = version.replace("~", "-").replace("+", "-")
    template = NOTES_TEMPLATE.read_text(encoding="utf-8")
    return template.format(version=version, kind=kind, tag=tag, asset=asset, base=base)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage Aludra update channels and releases.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_tag = sub.add_parser("tag-version")
    p_tag.add_argument("raw")
    p_tag.add_argument("--github-output", default="")
    p_beta = sub.add_parser("write-beta")
    p_beta.add_argument("--channels-dir", type=Path, required=True)
    p_beta.add_argument("--version", required=True)
    p_beta.add_argument("--url", required=True)
    p_beta.add_argument("--security", action="store_true")
    p_beta.add_argument("--notes", default="")
    p_beta.add_argument("--min-version", default="")
    p_beta.add_argument("--now", type=float, default=None)
    p_prom = sub.add_parser("promote")
    p_prom.add_argument("--channels-dir", type=Path, required=True)
    p_prom.add_argument("--version", default="")
    p_prom.add_argument("--auto-security", action="store_true")
    p_prom.add_argument("--now", type=float, default=None)
    p_prom.add_argument("--github-output", default="")
    p_ref = sub.add_parser("refresh")
    p_ref.add_argument("--channels-dir", type=Path, required=True)
    p_ref.add_argument("--now", type=float, default=None)
    p_stop = sub.add_parser("stop")
    p_stop.add_argument("--channels-dir", type=Path, required=True)
    p_stop.add_argument("--now", type=float, default=None)
    p_notes = sub.add_parser("notes")
    p_notes.add_argument("--version", required=True)
    p_notes.add_argument("--tag", required=True)
    p_notes.add_argument("--repo", default="")
    p_notes.add_argument("--security", action="store_true")
    p_notes.add_argument("--out", type=Path, default=None)
    return parser


def _dispatch(args: argparse.Namespace) -> dict[str, Any] | str:
    if args.command == "tag-version":
        result = parse_version(args.raw)
        write_github_output(args.github_output, result)
        return result
    if args.command == "write-beta":
        notes = tuple(item.strip() for item in args.notes.split(",") if item.strip())
        offer = BetaOffer(args.version, args.url, args.security, notes, args.min_version)
        return write_beta(args.channels_dir, offer, now=args.now)
    if args.command == "promote":
        outcome = promote(
            args.channels_dir,
            expected_version=args.version,
            auto_security=args.auto_security,
            now=args.now,
        )
        write_github_output(args.github_output, outcome)
        return outcome
    if args.command == "refresh":
        return {"refreshed": refresh_channels(args.channels_dir, now=args.now)}
    if args.command == "stop":
        return stop_beta(args.channels_dir, now=args.now)
    text = release_notes(args.version, args.tag, args.repo, security=args.security)
    if args.out is not None:
        write_atomic(args.out, text)
    return text


def main(argv: list[str] | None = None) -> int:
    """Run the requested channel management subcommand."""
    args = _build_parser().parse_args(argv)
    output = _dispatch(args)
    if isinstance(output, str):
        if args.out is None:
            print(output, end="")
    else:
        print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
