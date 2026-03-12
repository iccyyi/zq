#!/usr/bin/env python3
"""End-to-end tests for the session-memory helper script."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent / "session_memory.py"


class SessionMemoryCliTests(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_init_capture_restore_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir) / "workspace"
            root.mkdir()

            result = self.run_cli(
                "init",
                "--root",
                str(root),
                "--project-name",
                "Demo Workspace",
                "--overview",
                "Testing the session memory skill.",
                "--preference",
                "Reply in Chinese",
                "--preference",
                "Keep comments concise",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((root / ".session-memory" / "state.json").exists())
            self.assertTrue((root / "AGENTS.md").exists())
            self.assertTrue((root / "HANDOFF.md").exists())
            self.assertTrue((root / "TODO.md").exists())

            result = self.run_cli(
                "capture",
                "--root",
                str(root),
                "--focus",
                "Package the session-memory skill",
                "--completed",
                "Created the initial scaffold",
                "--next-step",
                "Run the validation command",
                "--reference",
                "C:/repo/src/main.py",
                "--todo-now",
                "Polish the metadata",
                "--todo-later",
                "Add shell-hook support if needed",
                "--done-recently",
                "Confirmed the write path",
                "--notes",
                "Keep the summary concise.",
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            result = self.run_cli("restore", "--root", str(root), "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads(result.stdout)
            self.assertEqual(state["project_name"], "Demo Workspace")
            self.assertEqual(
                state["preferences"],
                ["Reply in Chinese", "Keep comments concise"],
            )
            self.assertEqual(state["focus"], "Package the session-memory skill")
            self.assertEqual(state["next_steps"], ["Run the validation command"])
            self.assertEqual(state["todo_now"], ["Polish the metadata"])

            agents_text = (root / "AGENTS.md").read_text(encoding="utf-8")
            handoff_text = (root / "HANDOFF.md").read_text(encoding="utf-8")
            todo_text = (root / "TODO.md").read_text(encoding="utf-8")
            self.assertIn("session-memory:agents:start", agents_text)
            self.assertIn("Reply in Chinese", agents_text)
            self.assertIn("Package the session-memory skill", handoff_text)
            self.assertIn("Polish the metadata", todo_text)

            result = self.run_cli("validate", "--root", str(root))
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_capture_preserves_omitted_fields_and_clears_requested_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir) / "workspace"
            root.mkdir()

            result = self.run_cli("init", "--root", str(root), "--project-name", "Preserve Demo")
            self.assertEqual(result.returncode, 0, result.stderr)

            result = self.run_cli(
                "capture",
                "--root",
                str(root),
                "--overview",
                "Original overview",
                "--blocker",
                "Waiting on credentials",
                "--todo-now",
                "Inspect the deployment logs",
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            result = self.run_cli(
                "capture",
                "--root",
                str(root),
                "--focus",
                "Verify the production fix",
                "--clear",
                "blockers",
            )
            self.assertEqual(result.returncode, 0, result.stderr)

            result = self.run_cli("restore", "--root", str(root), "--format", "json")
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads(result.stdout)
            self.assertEqual(state["overview"], "Original overview")
            self.assertEqual(state["focus"], "Verify the production fix")
            self.assertEqual(state["blockers"], [])
            self.assertEqual(state["todo_now"], ["Inspect the deployment logs"])

    def test_init_preserves_existing_user_content_outside_managed_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir) / "workspace"
            root.mkdir()

            (root / "AGENTS.md").write_text(
                "# Existing Notes\n\nDo not remove this line.\n",
                encoding="utf-8",
            )

            result = self.run_cli("init", "--root", str(root))
            self.assertEqual(result.returncode, 0, result.stderr)

            agents_text = (root / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("Do not remove this line.", agents_text)
            self.assertIn("session-memory:agents:start", agents_text)


if __name__ == "__main__":
    unittest.main()
