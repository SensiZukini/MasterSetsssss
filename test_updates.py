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


    def test_appledouble_and_cameo_pages(self):
        from printing import pageset
        with tempfile.TemporaryDirectory() as td:
            shutil.copy(src, Path(td) / "demo.papack")
            (Path(td) / "._demo.papack").write_bytes(bytes.fromhex("00051607")+bytes(24))
            l = Library(scan(td, True))
            selection = l.select("Pokémon/6", defaults, [])
            for kind, rows in pageset(selection, defaults):
                if rows:
                    self.assertEqual(len({bool(e["via"]) for e in rows}), 1)
            (Path(td) / "bad.papack").write_bytes(b"not a pack")
            with self.assertRaises(ValueError):
                scan(td, True)

    def test_languages_and_cameo_choices(self):
        from printing import pageset
        with tempfile.TemporaryDirectory() as td:
            shutil.copy(src, Path(td) / "demo.papack")
            l = Library(scan(td, True))
            o = dict(defaults, splitLanguages=True, sort="Number")
            d = l.select("Pokémon/6", o, [])
            labels = [section(e, o) for e in d["entries"]]
            self.assertEqual(list(dict.fromkeys(labels)), ["English", "Japanese", "Cameos"])
            for label in ("English", "Japanese"):
                dates = [e["date"] for e in d["entries"] if section(e, o)==label]
                self.assertEqual(dates, sorted(dates))
            for kind, rows in pageset(d, o):
                if rows:
                    self.assertEqual(len({section(e,o) for e in rows}), 1)
            prior = [e["slot"] for e in reversed(d["entries"])]
            guest = next(e["card"] for e in d["entries"] if e["via"])
            l.apply_cameos({"6": {guest: False}})
            for g in ["Pokémon/6", "Cameos/6"]:
                self.assertNotIn(guest, [e["card"] for e in l.select(g,o,[])["entries"]])
            fixed = l.select("Pokémon/6", dict(o, keep=True), [], prior)
            self.assertEqual(prior, [e["slot"] for e in sorted(fixed["entries"], key=lambda e:e["pos"])])
            l.apply_cameos({})
            self.assertIn(guest, l.groups["Cameos/6"])
            self.assertFalse(l.select("Pokémon/6", dict(o, cameos=False), [])["cameos"])

    def test_move_only_documented_cameo_to_alternate_art(self):
        from test_folio import catalog
        from demo import pack
        with tempfile.TemporaryDirectory() as td:
            d = catalog()
            c, alt = [row[0] for row in d.execute(
                "select id from cards where id not in (select card_id from card_species where dex=1) limit 2")]
            d.execute("delete from cameos")
            d.execute("insert into cameos values(?,1,'tcgdex')", (c,))
            d.execute("update cards set painting_id='pokemon-communication-30in' where id=?", (c,))
            d.execute("update cards set painting_id='pokemon-communication-xz5t' where id=?", (alt,))
            d.commit()
            pack(Path(td)/"test.papack", {"catalog.sqlite":d.serialize()})
            l = Library(scan(td,True))
            self.assertEqual(list(l.groups["Cameos/1"]), [alt])
            self.assertNotIn("Cameos/25", l.groups)
            l.apply_cameos({"1":{c:True,alt:False}})
            self.assertEqual(list(l.groups["Cameos/1"]), [c])

    def test_corpus_stable_ids(self):
        from unittest.mock import patch
        base = starter()
        for lang, catalog in [("ja", "japanese"), ("en", "english")]:
            sid = catalog + "/drawings"
            info = dict(id=sid, lang=lang, date="2026-02-01", count=1, name="Drawings")
            row = dict(id="01", set=sid, name="Sample", artists=[dict(id="ink",name="Ink")],
                       species=[dict(id=25)], variants=[dict(id="plain",role="standard",name="Plain")])
            with patch.object(feed, "corpus_json", return_value={"cards":[row]}):
                package = feed.corpus_set(info, lambda s:None)
            base["extras"] = {sid:package, "repeat":package}
            model = Library(base)
            for group in ["Pokémon/25", "Artists/ink"]:
                selection = model.select(group, defaults, [])
                self.assertEqual([x["id"] for x in selection["entries"]], [key(sid+"/01","plain")])
                self.assertIn("CardCorpus draft",selection["issues"])
                self.assertEqual(selection["entries"][0]["lang"],lang)


if __name__ == "__main__":
    unittest.main()
