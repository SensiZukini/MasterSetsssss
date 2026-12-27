"""Offline regression tests. Use generated test packs as described in README."""

from test_folio import src
from rules import *
from printing import build
import online as feed
import unittest


class Additions(unittest.TestCase):
    def test_directory_and_update(self):
        base = starter()
        base["extras"] = {
            "demo": {
                "info": dict(
                    id="demo",
                    name="Demo Expansion",
                    series="Modern",
                    releaseDate="2026/01/10",
                ),
                "cards": [
                    dict(
                        id="demo-1",
                        number="1",
                        name="Not a name match",
                        artist="Demo Artist",
                        supertype="Pokémon",
                        nationalPokedexNumbers=[25, 6],
                        rarity="Rare",
                    )
                ],
            }
        }
        l = Library(base)
        self.assertEqual(len(l.species), 1025)
        self.assertEqual(
            len([g for g in l.names if g.startswith("Pokémon/")]), len(l.species)
        )
        self.assertEqual(len(l.groups["Pokémon/25"]), 1)
        self.assertEqual(len(l.groups["Pokémon/6"]), 1)
        self.assertEqual(len(l.groups["Pokémon/1"]), 0)
        self.assertEqual(len([g for g in l.names if g.startswith("Artists/")]), 1)
        data = l.select("Pokémon/25", defaults, [])
        self.assertIn("Printing not specified", data["issues"])
        self.assertEqual(data["entries"][0]["mode"], "None")
        with tempfile.TemporaryDirectory() as td:
            meta = build(Path(td), base, data, defaults, "test")
            self.assertEqual(meta["status"], "DRAFT")
        self.assertEqual(len(base["extras"]["demo"]["cards"]), 1)
        self.assertEqual(len(feed.index["files"]), len(l.species))

    def test_cameo_appendix(self):
        with tempfile.TemporaryDirectory() as td:
            shutil.copy(src, Path(td) / "drawings.papack")
            l = Library(scan(td, True))
            direct = l.select("Pokémon/6", dict(defaults, cameos=False), [])["entries"]
            combined = l.select("Pokémon/6", defaults, [])
            self.assertEqual(combined["entries"][: len(direct)], direct)
            self.assertEqual(combined["cameos"], 9)
            self.assertEqual(len(combined["entries"]), len(direct) + 9)
            self.assertTrue(
                all(
                    e["via"] in ("tcgdex", "same-painting")
                    for e in combined["entries"][len(direct) :]
                )
            )
            self.assertTrue(any("Cameos" in x for x in combined["issues"]))


if __name__ == "__main__":
    unittest.main()
