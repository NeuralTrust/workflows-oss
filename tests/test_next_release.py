"""Tests for scripts/next_release.py. Run: python3 -m unittest discover tests"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))

from next_release import latest_tag, next_version  # noqa: E402

REUSABLE = "on:\n  workflow_call:\n"
INTERNAL = "on:\n  push:\n"


class Versions(unittest.TestCase):
    def test_latest_tag_is_numeric_and_ignores_other_tags(self) -> None:
        self.assertEqual(latest_tag(["v1.9.0", "v1.10.0", "v2", "v3.0.0-rc.1"]), "v1.10.0")
        self.assertEqual(latest_tag([]), "")

    def test_next_version(self) -> None:
        self.assertEqual(next_version("v1.3.2", "patch"), "v1.3.3")
        self.assertEqual(next_version("v1.3.2", "minor"), "v1.4.0")
        self.assertEqual(next_version("v1.3.2", "major"), "v2.0.0")


class Release(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        for path in ("scripts/next_release.py", ".github/actions/semver-bump/semver_bump.py"):
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / path, self.repo / path)
        self.git("init", "-q", "-b", "main")
        self.write(".github/workflows/tests.yml", REUSABLE)
        self.write(".github/workflows/ci.yml", INTERNAL)
        self.commit("feat: first release")
        self.git("tag", "v1.3.0")

    def git(self, *args: str) -> None:
        identity = ["-c", "user.name=Ada", "-c", "user.email=ada@example.com"]
        signing = ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
        subprocess.run(
            ["git", *identity, *signing, *args], cwd=self.repo, check=True, capture_output=True
        )

    def write(self, path: str, text: str) -> None:
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text, encoding="utf-8")

    def commit(self, subject: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject)

    def version(self) -> str:
        output = self.repo / ".git" / "output"
        output.write_text("", encoding="utf-8")
        subprocess.run(
            [sys.executable, "scripts/next_release.py"],
            cwd=self.repo,
            check=True,
            capture_output=True,
            env={**os.environ, "GITHUB_OUTPUT": str(output)},
        )
        return output.read_text(encoding="utf-8").splitlines()[1]

    def test_reusable_workflow_change(self) -> None:
        self.write(".github/workflows/tests.yml", REUSABLE + "# changed\n")
        self.commit("fix: handle null")
        self.assertEqual(self.version(), "v1.3.1")

    def test_action_change_with_a_feature(self) -> None:
        self.write(".github/actions/new/action.yml", "name: New\n")
        self.commit("feat: add an action")
        self.assertEqual(self.version(), "v1.4.0")

    def test_deleted_reusable_workflow(self) -> None:
        (self.repo / ".github/workflows/tests.yml").unlink()
        self.commit("feat!: drop the tests workflow")
        self.assertEqual(self.version(), "v2.0.0")

    def test_internal_changes_do_not_release(self) -> None:
        self.write(".github/workflows/ci.yml", INTERNAL + "# changed\n")
        self.write("README.md", "docs\n")
        self.commit("feat: change our own CI")
        self.assertEqual(self.version(), "")

    def test_release_commit_beside_main(self) -> None:
        self.git("switch", "-q", "--detach")
        self.write(".github/workflows/tests.yml", REUSABLE + "# pinned to v1.4.0\n")
        self.commit("chore: release v1.4.0")
        self.git("tag", "v1.4.0")
        self.git("switch", "-q", "main")
        self.assertEqual(self.version(), "")
        self.write(".github/workflows/tests.yml", REUSABLE + "# changed\n")
        self.commit("fix: handle null")
        self.assertEqual(self.version(), "v1.4.1")


if __name__ == "__main__":
    unittest.main()
