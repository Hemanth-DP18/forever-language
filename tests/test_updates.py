"""Tests for the reviewable update workflow."""
import tempfile
import unittest
from pathlib import Path

from forever.updates import UpdateError, UpdateManager


class UpdateManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manager = UpdateManager(self.root)

    def test_proposal_does_not_change_file_and_review_shows_diff(self):
        target = self.root / "app.fr"
        target.write_text('print "old"\n', encoding="utf-8")
        proposal = self.manager.propose("app.fr", 'print "new"\n')
        self.assertEqual(target.read_text(encoding="utf-8"), 'print "old"\n')
        diff = self.manager.review(proposal)
        self.assertIn('-print "old"', diff)
        self.assertIn('+print "new"', diff)

    def test_apply_requires_explicit_host_approval(self):
        proposal = self.manager.propose("new.fr", 'print "safe"\n')
        with self.assertRaisesRegex(UpdateError, "Host approval"):
            self.manager.apply(proposal)
        self.assertFalse((self.root / "new.fr").exists())

    def test_approved_apply_and_rollback_restore_existing_file(self):
        target = self.root / "app.fr"
        target.write_text("old\n", encoding="utf-8")
        proposal = self.manager.propose("app.fr", "new\n")
        receipt = self.manager.apply(proposal, approved=True)
        self.assertEqual(target.read_text(encoding="utf-8"), "new\n")
        self.assertTrue(self.manager.rollback(receipt))
        self.assertEqual(target.read_text(encoding="utf-8"), "old\n")

    def test_rollback_removes_file_created_by_update(self):
        proposal = self.manager.propose("created.fr", "new file\n")
        receipt = self.manager.apply(proposal, approved=True)
        self.manager.rollback(receipt)
        self.assertFalse((self.root / "created.fr").exists())

    def test_rejects_path_traversal_and_absolute_paths(self):
        for path in ("../outside.txt", str(self.root.parent / "outside.txt")):
            with self.subTest(path=path):
                with self.assertRaises(UpdateError):
                    self.manager.propose(path, "blocked")

    def test_rejects_symlink_path(self):
        outside = self.root.parent / (self.root.name + "-outside")
        outside.mkdir()
        self.addCleanup(lambda: outside.rmdir())
        link = self.root / "linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks are not available")
        with self.assertRaisesRegex(UpdateError, "symbolic links"):
            self.manager.propose("linked/file.txt", "blocked")

    def test_detects_file_changed_after_proposal(self):
        target = self.root / "app.fr"
        target.write_text("before", encoding="utf-8")
        proposal = self.manager.propose("app.fr", "proposed")
        target.write_text("someone else's edit", encoding="utf-8")
        with self.assertRaisesRegex(UpdateError, "Target changed"):
            self.manager.apply(proposal, approved=True)

    def test_rollback_refuses_to_overwrite_later_changes(self):
        target = self.root / "app.fr"
        target.write_text("before", encoding="utf-8")
        proposal = self.manager.propose("app.fr", "approved")
        receipt = self.manager.apply(proposal, approved=True)
        target.write_text("later change", encoding="utf-8")
        with self.assertRaisesRegex(UpdateError, "refusing unsafe rollback"):
            self.manager.rollback(receipt)
        self.assertEqual(target.read_text(encoding="utf-8"), "later change")

    def test_rejects_non_text_content(self):
        with self.assertRaisesRegex(UpdateError, "must be a string"):
            self.manager.propose("app.fr", 123)

    def test_proposal_cannot_be_reused_after_apply(self):
        proposal = self.manager.propose("app.fr", "content")
        self.manager.apply(proposal, approved=True)
        with self.assertRaisesRegex(UpdateError, "Unknown"):
            self.manager.apply(proposal, approved=True)


if __name__ == "__main__":
    unittest.main()

    def test_exported_receipt_can_be_restored_after_restart(self):
        target = self.root / "app.fr"
        target.write_text("before\\n", encoding="utf-8")
        proposal = self.manager.propose("app.fr", "after\\n")
        receipt = self.manager.apply(proposal, approved=True)
        exported = self.manager.export_receipt(receipt)
        restored_manager = UpdateManager(self.root)
        restored = restored_manager.restore_receipt(exported)
        self.assertTrue(restored_manager.rollback(restored))
        self.assertEqual(target.read_text(encoding="utf-8"), "before\\n")

    def test_exported_receipt_can_remove_created_file_after_restart(self):
        proposal = self.manager.propose("created.fr", "new\\n")
        receipt = self.manager.apply(proposal, approved=True)
        exported = self.manager.export_receipt(receipt)
        restored_manager = UpdateManager(self.root)
        restored_manager.rollback(restored_manager.restore_receipt(exported))
        self.assertFalse((self.root / "created.fr").exists())

    def test_restore_rejects_invalid_receipt_data(self):
        bad = {"format_version": 1, "receipt_id": "x", "path": "app.fr",
               "applied_digest": "0" * 64, "previous_content": None}
        with self.assertRaisesRegex(UpdateError, "invalid identifier"):
            self.manager.restore_receipt(bad)
        with self.assertRaisesRegex(UpdateError, "Unsupported or invalid"):
            self.manager.restore_receipt({"format_version": True})
