"""Decide a release's semver bump: a Conventional Commits floor, then the model.

Reads its inputs from the environment (see action.yml) and the commits from
`git log`. Standard library only: it runs in the caller's job, with no setup.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
from typing import NamedTuple

LEVELS = {"patch": 0, "minor": 1, "major": 2}

# `type(scope)!: subject`. Types are case-insensitive in the specification.
SUBJECT = re.compile(r"^(?P<type>[a-z]+)(\((?P<scope>[^()]*)\))?(?P<breaking>!)?: ", re.IGNORECASE)
# The footer must start a line and is upper case in the specification, so prose
# that mentions a breaking change does not count.
BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: ", re.MULTILINE)
DEPENDENCY_SCOPES = {"deps", "deps-dev"}


class Commit(NamedTuple):
    sha: str
    author: str
    subject: str
    body: str


class Decision(NamedTuple):
    bump: str
    decided_by: str
    reason: str


def commit_level(commit: Commit) -> str:
    match = SUBJECT.match(commit.subject)
    if match and match["breaking"]:
        return "major"
    # Dependency bots paste the upstream changelog into the body. A breaking
    # change there is the dependency's, not ours.
    scope = (match["scope"] or "").lower() if match else ""
    if not commit.author.endswith("[bot]") and scope not in DEPENDENCY_SCOPES:
        if BREAKING_FOOTER.search(commit.body):
            return "major"
    if match and match["type"].lower() == "feat":
        return "minor"
    return "patch"


def floor(commits: list[Commit]) -> tuple[str, Commit | None]:
    """Return the lowest allowed bump and the newest commit that requires it."""
    bump, decisive = "patch", None
    for commit in commits:
        level = commit_level(commit)
        if LEVELS[level] > LEVELS[bump]:
            bump, decisive = level, commit
    return bump, decisive


def decide(commits: list[Commit], model_bump: str, model_reason: str, default_bump: str) -> Decision:
    lowest, commit = floor(commits)
    if commit is None:
        from_commits = "no commit is marked as a feature or a breaking change"
    else:
        kind = "a breaking change" if lowest == "major" else "a feature"
        from_commits = f"commit {commit.sha} is marked as {kind}: {commit.subject}"

    if model_bump:
        if LEVELS[model_bump] >= LEVELS[lowest]:
            return Decision(model_bump, "model", model_reason or "no reason given")
        return Decision(lowest, "commits", from_commits)

    if LEVELS[default_bump] > LEVELS[lowest]:
        return Decision(default_bump, "default_bump", "the model gave no answer")
    return Decision(lowest, "commits", from_commits)


def read_commits(previous_tag: str) -> list[Commit]:
    selection = [f"{previous_tag}..HEAD"] if previous_tag else ["-50"]
    log = subprocess.run(
        ["git", "log", "-z", "--format=%h%x1f%an%x1f%s%x1f%b", *selection, "--"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout
    return [Commit(*entry.split("\x1f", 3)) for entry in log.split("\0") if entry]


def write_output(name: str, value: str) -> None:
    # Random delimiter: commit subjects and the model's text are untrusted.
    delimiter = secrets.token_hex(16)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"{name}<<{delimiter}\n{value}\n{delimiter}\n")


def main() -> int:
    model_bump = os.environ.get("MODEL_BUMP", "")
    default_bump = os.environ.get("DEFAULT_BUMP", "") or "patch"
    if model_bump and model_bump not in LEVELS:
        print("::error::model_bump must be major, minor or patch")
        return 1
    if default_bump not in LEVELS:
        print("::error::default_bump must be major, minor or patch")
        return 1

    commits = read_commits(os.environ.get("PREVIOUS_TAG", ""))
    decision = decide(commits, model_bump, os.environ.get("MODEL_REASON", "").strip(), default_bump)
    lowest, _ = floor(commits)
    # The reason is not printed: a line that starts with `::` would be read as a
    # workflow command.
    print(
        f"Commits: at least {lowest}. Model: {model_bump or 'no answer'}. "
        f"Bump: {decision.bump}, decided by {decision.decided_by}."
    )
    write_output("bump_type", decision.bump)
    write_output("decided_by", decision.decided_by)
    write_output("reason", decision.reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
