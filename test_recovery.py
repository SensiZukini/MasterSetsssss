import unittest
from test_folio import src
from rules import Library, defaults
from packs import PackProblems, scan
from pathlib import Path
import tempfile, shutil


class Recovery(unittest.TestCase):
    def test_folder(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            shutil.copyfile(src, folder / "real.papack")
            mac = folder / "__MACOSX"
            mac.mkdir()
            (mac / "._real.papack").write_bytes(b"\0\x05\x16\x07" + bytes(24))
            clean = scan(folder, True)
            self.assertEqual(len(clean["metadata_files"]), 1)
            self.assertFalse(clean["excluded"])
            files = {"empty.papack": b"", "wrong.PAPACK": b"PK\x03\x04",
                     "short.papack": b"PAPACK01"+(5000).to_bytes(8,"little"),
                     "web.papack": b"<!DOCTYPE html>", "bad.papack": bytes(17)}
            for name, blob in files.items():
                (folder / name).write_bytes(blob)
            with self.assertRaises(PackProblems) as exc:
                scan(folder, True)
            e = exc.exception
            self.assertTrue(e.can_retry)
            for name in files:
                self.assertIn(name, str(e))
            draft = scan(folder, True, exclude=e.problems)
            self.assertEqual(len(draft["excluded"]), len(files))
            self.assertIn("Unreadable packs excluded", Library(draft).select("Pokémon/6", defaults, [])["issues"])
            (folder / "another.papack").write_bytes(b"")
            with self.assertRaises(PackProblems):
                scan(folder, True, exclude=e.problems)
            for name, blob in files.items():
                self.assertEqual((folder / name).read_bytes(), blob)

    def test_no_readable_catalog(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "bad.papack").write_bytes(b"")
            with self.assertRaises(PackProblems) as exc:
                scan(t, True)
            self.assertFalse(exc.exception.can_retry)


if __name__ == "__main__":
    unittest.main()
