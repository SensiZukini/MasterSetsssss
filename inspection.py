"""Local report generator. No images, pack folder paths or ownership data."""

from packs import *
from collections import Counter
from PIL import Image
import io


def report(lib, progress=lambda s: None):
    lines = [
        "# Local pack inspection",
        "",
        "Review before sharing. Contains filenames, catalog metadata and aggregate statistics.",
        "",
        "```",
    ]

    def add(*x):
        lines.append(" ".join(map(str, x)))

    add("Selected", Path(lib["path"]).name, lib["catalog_sha256"], lib["created"])
    used = Counter(Path(v[0]).name for v in lib["files"].values())
    for m in lib["packs"]:
        name = Path(m["path"]).name
        add(
            name,
            {
                k: m.get(k)
                for k in "format part parts fixture created pack_version catalog_sha256 total_bytes pack_total_bytes".split()
            },
            "matched payloads",
            used[name],
        )
    add("Missing", len(lib["missing"]), lib["missing"][:40])
    with closing(db(lib)) as d:
        q = lambda sql: list(d.execute(sql))
        tables = [
            t
            for t, in q(
                "select name from sqlite_master where type='table' order by name"
            )
            if re.fullmatch("[a-zA-Z_0-9]+", t)
        ]
        for t in tables:
            progress("Counting " + t)
            try:
                cols = [
                    r[1]
                    for r in q(f'pragma table_info("{t}")')
                    if re.fullmatch("[a-zA-Z_0-9]+", r[1])
                ]
                counts = q(
                    "select count(*),"
                    + ",".join(f'round(avg("{k}" is null)*100,3)' for k in cols)
                    + f' from "{t}"'
                )[0]
                add(t, counts[0], "NULL %", dict(zip(cols, counts[1:])))
            except sqlite3.Error as err:
                add(t, str(err))
        add("meta", q("select * from meta"))
        for t, k in [("variants", x) for x in "role finish edition stamp".split()] + [
            ("sets", "type"),
            ("distributions", "category"),
        ]:
            if t in tables:
                add(k, q(f"select {k},count(*) from {t} group by 1"))
        for t in ["card_artists", "card_species", "variants"]:
            add(
                t,
                "links per card",
                q(
                    f"select n,count(*) from (select id,(select count(*) from {t} where card_id=cards.id) n from cards) group by n"
                ),
                "orphans",
                q(
                    f"select count(*) from {t} where card_id not in (select id from cards)"
                ),
            )
        add(
            "No painting",
            q("select count(*) from cards where painting_id is null"),
            "set count mismatches",
            q(
                "select id from sets where card_count!=(select count(*) from cards where set_id=sets.id)"
            ),
            "foreign keys",
            q("pragma foreign_key_check")[:20],
        )
        add(
            "Duplicate cards / variants",
            q("select count(*)-count(distinct id) from cards"),
            q(
                "select count(*) from (select card_id,id from variants group by 1,2 having count(*)>1)"
            ),
        )
        count = Counter()
        for era, lang, path, digest, _ in d.execute(
            """select * from (select s.era_id,c.language,i.file,i.sha256,row_number() over(partition by s.era_id,c.language order by c.id) n from cards c join sets s on c.set_id=s.id join images i on c.image_id=i.image_id) where n<=4"""
        ):
            progress("Decoding " + str(era))
            try:
                buf = io.BytesIO()
                loc = lib["files"][path]
                check(loc[2] < 40000000, "Large picture")
                stream(loc, digest, buf)
                with Image.open(buf) as im:
                    check(im.width * im.height < 32000000, "Large picture")
                    im.load()
                    count[
                        era,
                        lang,
                        im.format,
                        im.size,
                        round(im.height / im.width, 4),
                        im.mode,
                    ] += 1
            except Exception as e:
                count[era, lang, "failed", str(e)[:100]] += 1
        add("Image samples", count)
    add("```")
    (root / "PACK_INSPECTION.md").write_text("\n".join(lines), "utf8")
    return "Saved PACK_INSPECTION.md in the local folder"
