"""Full synthetic update with an older catalog supplying unchanged images."""

import tempfile, os
from pathlib import Path

sandbox = tempfile.TemporaryDirectory()
os.environ["FOLIO_HOME"] = sandbox.name
import app as a
from demo import pack

src = Path(os.environ.get("FOLIO_DEMO", "/tmp/demo.papack"))
p = a.root / "input"
p.mkdir()
a.shutil.copyfile(src, p / "old.papack")
a.install(p, True)
g = "Pokémon/6"
o = dict(a.defaults, keep=True)
data, fp, pk = a.choose(g, o)
positions = [x["slot"] for x in data["entries"]]
a.prefs["positions"][pk] = dict(pockets=9, slots=positions)
a.prefs["options"][g] = o
a.prefs["history"][g] = dict(fp=fp)
d = a.sqlite3.connect(":memory:")
with a.closing(a.db(a.active)) as db:
    db.backup(d)
c = data["entries"][0]["card"]
v = data["entries"][0]["variant"]
d.execute("update cards set name='New label' where id=?", (c,))
d.execute("update variants set id=? where card_id=? and id=?", ("new-key", c, v))
d.commit()
pack(p / "part1.papack", {"catalog.sqlite": d.serialize()}, fmt=3, date=2)
a.install(p, True)
report = a.get("report")
assert not a.active["missing"] and g in report["affected"]
assert report["cards"]["changed"][c]["name"][1] == "New label"
assert report["variants"]["added"] == [a.key(c, "new-key")]
items = a.choose(g, o)[0]["entries"]
assert items[0]["empty"] and items[-1]["new"]
assert [e["slot"] for e in items[:-1]] == positions
(p / "bad.papack").write_bytes(b"bad")
before = a.active
try:
    a.install(p, True)
except ValueError:
    pass
else:
    raise AssertionError()
assert a.active == before
print(
    "Changes, affected list, vacancy, appended printing, failed-import rollback passed."
)
