import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.restore_snapshots import expected_files, import_archive, missing_files, restore


class RestoreSnapshotTests(unittest.TestCase):
    def test_membership_and_directories(self):
        paths = expected_files()
        self.assertEqual(len(paths), 87)
        self.assertNotIn("data/market/risk-panel/SPY_2010_2025.csv", paths)
        self.assertIn("data/market/replication/SPY_2010_2026.csv", paths)
        self.assertIn("data/market/size-validation/MBB_2010_2026.csv", paths)
        self.assertTrue(all(len(bytes.fromhex(h)) == 32 for h in paths.values()))

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.raw = {"A.csv": b"first\n", "B.csv": b"second\n"}
        self.expected = {k: sha256(v).hexdigest() for k, v in self.raw.items()}

    def test_import_reads_only_expected_files_and_is_idempotent(self):
        archive = self.root / "course.zip"
        with ZipFile(archive, "w") as out:
            for key, value in self.raw.items():
                out.writestr(key, value)
            out.writestr("unrelated.txt", "ignore this entry")
        self.assertEqual(import_archive(self.root, self.expected, archive), 2)
        self.assertEqual(import_archive(self.root, self.expected, archive), 0)
        self.assertFalse((self.root / "unrelated.txt").exists())
        self.assertEqual(missing_files(self.root, self.expected), {})

    def test_missing_or_changed_member_does_not_leave_partial_import(self):
        archive = self.root / "course.zip"
        with ZipFile(archive, "w") as out:
            out.writestr("A.csv", self.raw["A.csv"])
        with self.assertRaisesRegex(ValueError, "lacks B.csv"):
            import_archive(self.root, self.expected, archive)
        with ZipFile(archive, "a") as out:
            out.writestr("B.csv", b"different")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            import_archive(self.root, self.expected, archive)
        self.assertFalse((self.root / "A.csv").exists())
        self.assertFalse((self.root / "B.csv").exists())

    def test_changed_local_file_is_preserved(self):
        existing = self.root / "B.csv"
        existing.write_bytes(b"my local data")
        with self.assertRaisesRegex(ValueError, "Refusing to replace"):
            restore(self.root, self.expected, self.raw.__getitem__)
        self.assertFalse((self.root / "A.csv").exists())
        self.assertEqual(existing.read_bytes(), b"my local data")


if __name__ == "__main__":
    unittest.main()
