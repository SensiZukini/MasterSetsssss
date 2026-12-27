import os, tempfile, unittest

tmp = tempfile.TemporaryDirectory()
os.environ["FOLIO_HOME"] = tmp.name
from printing import *
from demo import pack, sha
import sys

src = Path(os.environ.get("FOLIO_DEMO", "/tmp/demo.papack"))


def catalog():
    with src.open("rb") as f:
        f.read(8)
        m = json.loads(f.read(int.from_bytes(f.read(8), "little")))
        d = sqlite3.connect(":memory:")
        d.deserialize(f.read(m["entries"][0]["size"]))
        return d


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = root / "fixture"
        folder.mkdir()
        shutil.copy(src, folder / "demo.papack")
        cls.lib = Library(scan(folder, True))

    def setUp(self):
        self.p = root / self._testMethodName
        self.p.mkdir()

    def test_import(self):
        d = catalog()
        d.execute("delete from images")

        def data(a):
            d.execute("delete from images")
            for k, v in {"a": a, "b": b"old"}.items():
                d.execute(
                    "insert into images values(?,?,'test',?,?)", (k, k, sha(v), len(v))
                )
            d.commit()
            return d.serialize()

        old = data(b"old")
        new = data(b"new")
        for fmt in (2, 3):
            p = self.p / str(fmt)
            p.mkdir()
            if fmt == 3:
                d.execute("create table pack_files(file,sha256,bytes,part)")
                new = data(b"new")
            pack(p / "z.papack", {"catalog.sqlite": new, "a": b"new"}, fmt=fmt, date=3)
            self.assertEqual(scan(p, True)["missing"], ["b"])
            pack(p / "y.papack", {"catalog.sqlite": old, "a": b"old", "b": b"old"})
            lib = scan(p, True)
            self.assertFalse(lib["missing"])
            self.assertTrue(lib["files"]["a"][0].endswith("z.papack"))
            pack(p / "a.papack", {"b": b"old"}, sha(new), fmt, 2, 3)
            self.assertFalse(scan(p, True)["missing"])
            (p / "z.papack").unlink()
            (p / "y.papack").unlink()
            with self.assertRaisesRegex(ValueError, "Part 1"):
                scan(p, True)

    def test_bad(self):
        p = self.p / "a.papack"
        for k in ["", ":", "a//b", "/root", "../b", "a/./b", "a\\c", "a/"]:
            pack(p, {"catalog.sqlite": b"abc", k: b""})
            with self.assertRaises(ValueError):
                manifest(p)
        pack(p, {"catalog.sqlite": b"abc"})
        with self.assertRaisesRegex(ValueError, "Fixture"):
            scan(self.p)
        good = p.read_bytes()
        for b in [
            good[:-1],
            good + b"1",
            b"0" + good[1:],
            good[:-1] + b"d",
            b"PAPACK01" + (200000001).to_bytes(8, "little"),
        ]:
            p.write_bytes(b)
            with self.assertRaises(ValueError):
                scan(self.p, True)
        d = catalog()
        d.execute("update meta set value='8' where key='schema_version'")
        d.commit()
        pack(p, {"catalog.sqlite": d.serialize()})
        with self.assertRaisesRegex(ValueError, "schema"):
            scan(self.p, True)

    def test_rules(self):
        self.assertEqual(
            [
                form(x)
                for x in [
                    "M",
                    "Dark Charizard",
                    "Mega Charizard",
                    "Alolan Raichu",
                    "Unown X",
                    "Pikachu VMAX",
                ]
            ],
            ["Unclassified", "Unclassified", "Mega", "Alolan", "Unown X", "VMAX"],
        )
        l = self.lib

        def rows(**k):
            return l.select("Custom/all", dict(defaults, **k), [])["entries"]

        for role in roles:
            self.assertEqual(
                sum(e["role"] == role for e in rows(roles=[role])),
                sum(e["role"] == role for e in l.variants.values()),
            )
        r = rows()
        self.assertEqual(len(r), 1772)
        self.assertEqual(set(e["mode"] for e in r), {"Exact", "Stand-in"})
        self.assertTrue(
            all(e["caption"].startswith("Shows") for e in r if e["mode"] == "Stand-in")
        )
        self.assertIn("None", {e["mode"] for e in rows(stand=False)})
        self.assertFalse(
            any(
                "Unlimited" in e["printing"]
                for e in r
                if not e["filters"]["edition"]
                and "Unlimited" not in l.variants[e["id"]]["name"]
            )
        )
        self.assertEqual(
            len(rows(scope="Artwork")), len({e["painting"] or e["card"] for e in r})
        )
        self.assertLess(
            len(rows(scope="Artwork")),
            sum(len(rows(lang=x, scope="Artwork")) for x in ("en", "ja")),
        )
        self.assertEqual(
            status({"issues": []}, l.lib), "VERIFIED AGAINST CATALOG 2026-01-01"
        )
        self.assertEqual(status(l.select("Pokémon/6", defaults, []), l.lib), "DRAFT")

    def test_diff(self):
        d = catalog()
        c = "english/base-set/4"
        d.execute("update cards set name='Altered' where id=?", (c,))
        d.execute(
            "update sets set english_name='World Championships A' where id='english/base-set'"
        )
        d.execute("insert into card_species values(?,25)", (c,))
        artist = d.execute(
            "select id from artists where name!='Mitsuhiro Arita' limit 1"
        ).fetchone()[0]
        d.execute("insert into card_artists values(?,?)", (c, artist))
        d.execute("delete from variants where card_id='english/base-set/1'")
        d.execute("update variants set role='unknown' where card_id=?", (c,))
        d.commit()
        pack(self.p / "new.papack", {"catalog.sqlite": d.serialize()})
        l = Library(scan(self.p, True))
        self.assertIn("name", difference(self.lib, l)["cards"]["changed"][c])
        for g in ("Artists/" + artist, "Pokémon/25", "Pokémon/6"):
            self.assertIn(c, l.groups[g])
            self.assertFalse(
                any(e["card"] == c for e in l.select(g, defaults, [])["entries"])
            )
            self.assertIn(
                "Unknown role unknown",
                l.select(g, dict(defaults, world=True), [])["issues"],
            )
        self.assertIsNone(l.entries["english/base-set/1"][0]["variant"])
        self.assertEqual(
            [e["slot"] for e in seat([dict(slot="c"), dict(slot="a")], ["a", "b"])],
            ["a", "b", "c"],
        )
        self.assertTrue(seat([], ["a"])[0]["empty"])


if __name__ == "__main__":
    unittest.main()
