"""Queue and package navigation tests. Run in a separate process."""
import os
import tempfile
import unittest
from unittest.mock import patch

sandbox = tempfile.TemporaryDirectory()
os.environ["FOLIO_HOME"] = sandbox.name
import app


class Exports(unittest.TestCase):
    def test_clear_and_open(self):
        folder = app.exports / "Folio-Sample"
        folder.mkdir()
        sheet = folder / "Sheets-001.pdf"
        sheet.write_bytes(b"sample")
        other = app.exports / "Folio-Checklist"
        other.mkdir()
        (other / "Checklist-001.pdf").write_bytes(b"sample")
        app.jobs[:] = [dict(id=s, state=s, path=folder.name)
                       for s in ("done", "failed", "cancelled", "pending", "running")]
        running = app.jobs[-1]
        app.prefs["history"]["test"] = {"path":folder.name}
        app.prefs["positions"]["test"] = [1]
        app.save()
        before = app.get("prefs")
        with patch.object(app, "showfolder") as show:
            app.action("open", dict(exports=True, id="done"))
            show.assert_called_once_with(folder)
            app.action("open", dict(exports=True, all=True))
            show.assert_called_with(app.exports)
        self.assertEqual(app.action("clearHistory", {}), 3)
        self.assertEqual(app.get("jobs"), app.jobs)
        self.assertIs(app.jobs[-1], running)
        self.assertEqual([j["state"] for j in app.jobs], ["pending","running"])
        self.assertEqual(app.get("prefs"), before)
        self.assertEqual(sheet.read_bytes(), b"sample")
        self.assertEqual(app.export_folder(), folder)
        self.assertEqual(app.action("clearHistory", {}), 0)
        with self.assertRaises(ValueError):
            app.export_folder("done")
        sheet.unlink()
        self.assertEqual(app.export_folder(), other)


if __name__ == "__main__":
    unittest.main()
