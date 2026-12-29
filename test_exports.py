"""Queue and package navigation tests. Run in a separate process."""
import os
import tempfile
import unittest
from unittest.mock import patch

sandbox = tempfile.TemporaryDirectory()
os.environ["FOLIO_HOME"] = sandbox.name
import app


class Exports(unittest.TestCase):
    def test_combined_editions(self):
        master = {"entries": [], "artwork": {"entries": []}}
        settings = dict(app.defaults, scope="Both", paper="Both", style="All",
                        contents=["Sheets", "Ink saver", "Checklist", "Printing guide"])
        variants = list(app.editions(master, settings))
        self.assertEqual(len(variants), len({label for label, _, _ in variants}))
        sheets = [(data, o) for label, data, o in variants if label.startswith("Sheets")]
        self.assertEqual(len(sheets), 12)
        self.assertEqual({(o["scope"], o["paper"], o["style"]) for _, o in sheets},
                         {(scope, paper, style) for scope in ("Printings", "Artwork")
                          for paper in ("A4", "Letter") for style in ("Colour", "Grey", "Text")})
        for data, o in sheets:
            self.assertIs(data, master if o["scope"] == "Printings" else master["artwork"])
        self.assertEqual(sum(label.startswith("Printing guide") for label, _, _ in variants), 2)
        self.assertEqual(sum(label.startswith("Checklist") for label, _, _ in variants), 4)
        self.assertEqual(len(variants), 18)

    def test_three_languages(self):
        en, ja = {"entries": [{"lang":"en"}]}, {"entries": [{"lang":"ja"}]}
        both = {"entries": en["entries"] + ja["entries"], "singleLanguages": {"en":en, "ja":ja}}
        options = dict(app.defaults, lang="All", contents=["Sheets", "Printing guide"])
        variants = list(app.editions(both, options))
        self.assertEqual([label for label, _, _ in variants],
                         ["Sheets-English", "Sheets-Japanese", "Sheets-Combined", "Printing guide"])
        self.assertEqual([o["lang"] for _, _, o in variants], ["en", "ja", "Both", "Both"])
        self.assertEqual([data for _, data, _ in variants], [en, ja, both, both])
        ja["entries"] = []
        self.assertFalse(any("Japanese" in label for label, _, _ in app.editions(both, options)))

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
