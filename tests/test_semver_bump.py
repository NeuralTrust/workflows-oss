"""Tests for .github/actions/semver-bump. Run: python3 -m unittest discover tests"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ACTION = pathlib.Path(__file__).resolve().parents[1] / ".github/actions/semver-bump"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ACTION))

from semver_bump import Commit, commit_level, decide  # noqa: E402


def commit(subject: str, body: str = "", author: str = "Ada") -> Commit:
    return Commit("abc1234", author, subject, body)


class CommitLevel(unittest.TestCase):
    def test_levels(self) -> None:
        cases = {
            "feat!: drop the v1 API": "major",
            "feat(api)!: drop the v1 API": "major",
            "fix(api)!: reject empty names": "major",
            "feat: add an endpoint": "minor",
            "feat(api): add an endpoint": "minor",
            "Feat: add an endpoint": "minor",
            "fix: handle null": "patch",
            "chore(deps): bump x from 1 to 2": "patch",
            "docs: explain feat: prefixes": "patch",
            "feature flags are now read once": "patch",
            "Merge pull request #1 from org/feat/thing": "patch",
            "Stop now! really": "patch",
        }
        for subject, expected in cases.items():
            with self.subTest(subject):
                self.assertEqual(commit_level(commit(subject)), expected)

    def test_breaking_footer(self) -> None:
        for footer in ("BREAKING CHANGE: the key is gone", "BREAKING-CHANGE: the key is gone"):
            with self.subTest(footer):
                self.assertEqual(commit_level(commit("fix: x", f"Why.\n\n{footer}")), "major")

    def test_prose_about_breaking_changes_is_not_a_footer(self) -> None:
        for body in ("This is not a BREAKING CHANGE: nothing moves.", "> BREAKING CHANGE: quoted", "breaking change: x"):
            with self.subTest(body):
                self.assertEqual(commit_level(commit("fix: x", body)), "patch")

    def test_upstream_changelog_in_a_dependency_bump_is_ignored(self) -> None:
        body = "Release notes\n\nBREAKING CHANGE: upstream dropped Node 18"
        self.assertEqual(commit_level(commit("chore(deps): bump x", body)), "patch")
        self.assertEqual(commit_level(commit("build: bump x", body, "dependabot[bot]")), "patch")


class Decide(unittest.TestCase):
    breaking = [commit("fix: a"), commit("feat(x)!: b"), commit("feat: c")]
    feature = [commit("fix: a"), commit("feat: c")]
    fixes = [commit("fix: a")]

    def check(self, commits, model, default, bump, decided_by) -> None:
        decision = decide(commits, model, "because", default)
        self.assertEqual((decision.bump, decision.decided_by), (bump, decided_by))

    def test_failed_call_uses_the_commits(self) -> None:
        self.check(self.breaking, "", "patch", "major", "commits")
        self.check(self.feature, "", "patch", "minor", "commits")
        self.check(self.fixes, "", "patch", "patch", "commits")

    def test_failed_call_keeps_a_higher_default_bump(self) -> None:
        self.check(self.fixes, "", "minor", "minor", "default_bump")
        self.check(self.breaking, "", "minor", "major", "commits")

    def test_model_never_lowers_the_floor(self) -> None:
        self.check(self.breaking, "patch", "patch", "major", "commits")
        self.check(self.feature, "patch", "patch", "minor", "commits")

    def test_model_may_raise_the_floor(self) -> None:
        self.check(self.fixes, "minor", "patch", "minor", "model")
        self.check(self.feature, "major", "patch", "major", "model")

    def test_default_bump_does_not_apply_when_the_model_answers(self) -> None:
        self.check(self.fixes, "patch", "minor", "patch", "model")

    def test_reason_names_the_commit(self) -> None:
        self.assertIn("feat(x)!: b", decide(self.breaking, "patch", "because", "patch").reason)


class EndToEnd(unittest.TestCase):
    """Runs the script as the action does, against a real git history."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.git("init", "-q")

    def git(self, *args: str) -> None:
        identity = ["-c", "user.name=Ada", "-c", "user.email=ada@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(
            ["git", *identity, "-c", "core.hooksPath=/dev/null", *args], cwd=self.repo, check=True
        )

    def commit(self, message: str) -> None:
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def run_action(self, **env: str) -> dict[str, str]:
        output = self.repo / "output"
        output.write_text("")
        subprocess.run(
            [sys.executable, str(ACTION / "semver_bump.py")],
            cwd=self.repo,
            env={**os.environ, "GITHUB_OUTPUT": str(output), **env},
            check=True,
            capture_output=True,
        )
        lines, values = iter(output.read_text().splitlines()), {}
        for line in lines:
            name, delimiter = line.split("<<")
            values[name] = "\n".join(iter(lambda: next(lines), delimiter))
        return values

    def test_only_commits_after_the_tag_count(self) -> None:
        self.commit("feat!: old break")
        self.git("tag", "v1.0.0")
        self.commit("fix: a")
        self.assertEqual(self.run_action(PREVIOUS_TAG="v1.0.0")["bump_type"], "patch")
        self.commit("feat: b\n\nBody.\n\nBREAKING CHANGE: the key is gone")
        self.commit("fix: c")
        result = self.run_action(PREVIOUS_TAG="v1.0.0", MODEL_BUMP="patch", MODEL_REASON="looks small")
        self.assertEqual((result["bump_type"], result["decided_by"]), ("major", "commits"))
        self.assertIn("feat: b", result["reason"])

    def test_no_previous_tag(self) -> None:
        self.commit("feat: first")
        self.assertEqual(self.run_action()["bump_type"], "minor")


if __name__ == "__main__":
    unittest.main()
