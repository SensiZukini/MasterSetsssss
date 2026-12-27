import sys, sqlite3, json, io, collections
from PIL import Image

print(
    "# Pack inspection\n\nNo real packs available. Generated files only. CI payloads are fake bytes, not decodable pictures. Demo includes generated scenes and synthetic links.\n\n```"
)
for p in sys.argv[2:]:
    f = open(p, "rb")
    assert f.read(8) == b"PAPACK01"
    m = json.loads(f.read(int.from_bytes(f.read(8), "little")))
    print(p, {k: v for k, v in m.items() if k != "entries"})
    if "demo" not in p:
        continue
    d = sqlite3.connect(":memory:")
    d.deserialize(f.read(m["entries"][0]["size"]))
    d.execute("pragma query_only=on")
    c = collections.Counter()
    for e in m["entries"][1:]:
        try:
            im = Image.open(io.BytesIO(f.read(e["size"])))
            im.load()
            c[im.format, im.size, round(im.height / im.width, 4), im.mode] += 1
        except Exception:
            c["failed"] += 1
    print(c)
    q = lambda sql: list(d.execute(sql))
    for (t,) in q("select name from sqlite_master where type='table'"):
        cols = [r[1] for r in q(f'pragma table_info("{t}")')]
        print(
            t,
            q(f'select count(*) from "{t}"')[0][0],
            "NULL %",
            dict(
                zip(
                    cols,
                    q(
                        "select "
                        + ",".join(f'round(avg("{k}" is null)*100,2)' for k in cols)
                        + f' from "{t}"'
                    )[0],
                )
            ),
        )
    print(q("select * from meta"))
    for t, k in [("variants", x) for x in "role finish edition stamp".split()] + [
        ("sets", "type"),
        ("distributions", "category"),
    ]:
        print(k, q(f"select {k},count(*) from {t} group by 1"))
    for t in ["card_artists", "card_species", "variants"]:
        print(
            t,
            "links per card",
            q(
                f"select n,count(*) from (select id,(select count(*) from {t} where card_id=cards.id) n from cards) group by n"
            ),
            "orphans",
            q(f"select count(*) from {t} where card_id not in (select id from cards)"),
        )
    print(
        "missing painting",
        q("select count(*) from cards where painting_id is null"),
        "set mismatch",
        q(
            "select id from sets where card_count!=(select count(*) from cards where set_id=sets.id)"
        ),
        "foreign keys",
        q("pragma foreign_key_check")[:10],
    )
    print(
        "duplicates",
        q("select count(*)-count(distinct id) from cards"),
        q(
            "select count(*) from (select card_id,id from variants group by 1,2 having count(*)>1)"
        ),
    )
    a = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
    ids = set(a.execute("select card from art_crops"))
    print("sidecar overlap", len(ids & set(q("select id from cards"))), len(ids))
    print("No explicit form field identified.\n```")
