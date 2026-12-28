#!/usr/bin/env python3
"""Decide whether a push to main needs a release, and which version it gets.

A release is due when a file that callers use changed since the last vX.Y.Z tag:
a reusable workflow or a composite action. The version follows the Conventional
Commits since that tag (`type!:` major, `feat:` minor, anything else patch).

Writes `version` (empty when no release is due), `previous` and `reason` to
GITHUB_OUTPUT. Requires a checkout with full history and tags.
"""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / ".github/actions/semver-bump"))

from semver_bump import decide, read_commits, write_output  # noqa: E402

TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
REUSABLE = re.compile(r"^\s{2}workflow_call:", re.MULTILINE)
ACTIONS = ".github/actions/"
WORKFLOWS = ".github/workflows/"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def latest_tag(tags: list[str]) -> str:
    """Return the highest vX.Y.Z tag, or an empty string."""
    releases = [tag for tag in tags if TAG.match(tag)]
    return max(releases, key=lambda tag: tuple(map(int, TAG.match(tag).groups())), default="")


def next_version(previous: str, bump: str) -> str:
    major, minor, patch = map(int, TAG.match(previous).groups())
    if bump == "major":
        return f"v{major + 1}.0.0"
    if bump == "minor":
        return f"v{major}.{minor + 1}.0"
    return f"v{major}.{minor}.{patch + 1}"


def show(ref: str, path: str) -> str:
    """Return a file's content at a ref, or an empty string when it is absent."""
    result = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def shipped_changes(previous: str) -> list[str]:
    """Return the changed files that callers use."""
    # A release commit may sit beside main, so compare with the main commit it
    # was cut from.
    base = git("merge-base", previous, "HEAD").strip()
    changed = git("diff", "--name-only", "--no-renames", base, "HEAD", "--", ACTIONS, WORKFLOWS)
    return [
        path
        for path in changed.splitlines()
        if path.startswith(ACTIONS)
        or any(REUSABLE.search(show(ref, path)) for ref in (base, "HEAD"))
    ]


def main() -> int:
    previous = latest_tag(git("tag", "--list", "v*").split())
    if not previous:
        print("::error::No vX.Y.Z tag found. Create the first release by hand.")
        return 1

    version = reason = ""
    changed = shipped_changes(previous)
    if changed:
        decision = decide(read_commits(previous), "", "", "patch")
        version, reason = next_version(previous, decision.bump), decision.reason
        print(f"{previous} -> {version} ({decision.bump}). Changed: {', '.join(changed)}")
    else:
        print(f"Nothing that callers use changed since {previous}: no release.")

    if os.environ.get("GITHUB_OUTPUT"):
        write_output("version", version)
        write_output("previous", previous)
        write_output("reason", reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
