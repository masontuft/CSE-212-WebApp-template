"""Regression checks for placeholder usernames in the grading privacy gate.

Run with python -m unittest agents.grading_pipeline.test_leak_check.
All identities and file contents here are synthetic. These checks ensure that
missing usernames do not block ordinary comments while real identifiers still do.
"""

import tempfile
import unittest
from pathlib import Path

from . import leak_check


class PlaceholderLeakCheckTests(unittest.TestCase):
    """Keep the exact placeholder exception separate from real identity checks."""

    def test_placeholder_variants_do_not_flag_code(self):
        """Ignore the missing-username marker with surrounding space or mixed case."""
        for handle in ("none", "NONE", "NoNe", " none "):
            with self.subTest(handle=handle):
                roster = [{"folder": "ExampleStudent", "github": handle}]
                fragments = leak_check.name_fragments(roster)
                self.assertEqual(leak_check.scan_text("// none of the songs match", fragments), [])

    def test_real_handles_containing_none_are_still_checked(self):
        """Only the exact placeholder is exempt, not usernames containing it."""
        fragments = leak_check.name_fragments([
            {"folder": "ExampleStudent", "github": "noneCoder42"}
        ])
        self.assertIn("noneCoder42", leak_check.scan_text("author: noneCoder42", fragments))

    def test_names_remain_checked_for_placeholder_users(self):
        """An absent username does not remove the student's name from the gate."""
        fragments = leak_check.name_fragments([
            {"folder": "ExampleStudent", "github": "none"}
        ])
        findings = leak_check.scan_text("ExampleStudent Example Student", fragments)
        for name in ("ExampleStudent", "Example", "Student"):
            self.assertIn(name, findings)

    def test_none_as_a_folder_name_is_not_exempt(self):
        """The exception applies only to the GitHub column, not student names."""
        fragments = leak_check.name_fragments([{"folder": "none", "github": "none"}])
        self.assertIn("none", leak_check.scan_text("none", fragments))

    def test_email_and_repository_references_remain_blocked(self):
        """Generic identity patterns still block a file even with no username."""
        fragments = leak_check.name_fragments([
            {"folder": "ExampleStudent", "github": "none"}
        ])
        findings = leak_check.scan_text(
            "student@example.test git@github.com:school/project.git", fragments
        )
        self.assertIn("student@example.test", findings)
        self.assertIn("git@github.com:", findings)

    def test_nested_source_files_and_git_metadata(self):
        """Scan nested project files without flagging comments about none."""
        roster = [{"folder": "ExampleStudent", "github": "none"}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "student-001" / "PlaylistTests"
            project.mkdir(parents=True)
            source = project / "FunctionalTests.cs"
            source.write_text("// none of the songs match", encoding="utf-8")
            self.assertEqual(leak_check.scan_masked_dir(root, roster), [])
            source.write_text("// ExampleStudent", encoding="utf-8")
            self.assertTrue(leak_check.scan_masked_dir(root, roster))
            source.write_text("// none", encoding="utf-8")
            (project / ".git").mkdir()
            self.assertTrue(leak_check.scan_masked_dir(root, roster))
