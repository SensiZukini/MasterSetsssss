"""Independent measurements on marked generated data. Run after tests with FOLIO_DEMO set."""

import test_folio as t
from printing import *
import fitz

t.Tests.setUpClass()
lib = t.Tests.lib
cases = [
    ("Pokémon/6", "exists(select 1 from card_species where card_id=c.id and dex=6)"),
    (
        "Pokémon/465",
        "exists(select 1 from card_species where card_id=c.id and dex=465)",
    ),
    (
        "Artists/ken-sugimori",
        "exists(select 1 from card_artists where card_id=c.id and artist_id='ken-sugimori')",
    ),
    (
        "Sets/japanese/expansion-pack-base-set",
        "c.set_id='japanese/expansion-pack-base-set'",
    ),
    ("Pokémon/25", "exists(select 1 from card_species where card_id=c.id and dex=25)"),
    ("Pokémon/6", "exists(select 1 from card_species where card_id=c.id and dex=6)"),
    (
        "Evolution/bulbasaur",
        "exists(select 1 from card_species where card_id=c.id and dex in (1,2,3))",
    ),
    ("Cameos/6", "exists(select 1 from cameos where card_id=c.id and dex=6)"),
    (
        "Connecting/demo-a",
        "exists(select 1 from pieces where card_id=c.id and group_key='demo-a')",
    ),
]
for paper in ["A4", "Letter"]:
    for i, (g, pred) in enumerate(cases):
        o = dict(
            defaults,
            cameos=False,
            paper=paper,
            lang="ja" if i == 3 else "Both",
            scope="Artwork" if i == 5 else "Printings",
        )
        data = lib.select(g, o, [])
        folder = root / f"{paper}{i}"
        meta = build(folder, lib.lib, data, o, "demo")
        with closing(db(lib.lib)) as d:
            sql = f"""select c.id,v.id,c.name,c.number,v.image_id,c.image_id,v.image_exact from cards c join variants v on c.id=v.card_id where v.role not in ('error','test','oversized','serial_code') and {pred} order by c.released_sort,c.set_id,c.id,v.sort,v.id"""
            if i == 5:
                sql = (
                    """select id,vid,name,number,vi,ci,ie from (select c.*,v.id vid,v.image_id vi,c.image_id ci,v.image_exact ie,v.sort vs,row_number() over(partition by coalesce(c.painting_id,c.id) order by v.image_exact desc,c.released_sort,c.set_id,c.id,v.sort,v.id) rn from cards c join variants v on c.id=v.card_id where v.role not in ('error','test','oversized','serial_code') and """
                    + pred
                    + ") where rn=1 order by released_sort,set_id,id,vs,vid"
                )
            results = list(d.execute(sql))
        ids = {key(c, v) for c, v, *_ in results}
        entries = json.loads((folder / "manifest.json").read_text("utf8"))["entries"]
        assert ids == {e["id"] for e in entries} and len(ids) == len(entries), (
            i,
            len(ids),
            len(entries),
        )
        texts = ""
        rects = 0
        pages = 0
        for path in sorted(folder.glob("*.pdf")):
            with fitz.open(path) as doc:
                for page in doc:
                    pages += 1
                    assert (
                        abs(page.rect.width / mm - (210 if paper == "A4" else 215.9))
                        < 0.15
                        and abs(
                            page.rect.height / mm - (297 if paper == "A4" else 279.4)
                        )
                        < 0.15
                    )
                    assert page.get_text().strip()
                    for f in page.get_fonts():
                        assert doc.extract_font(f[0])[3]
                    for block in page.get_text("blocks"):
                        assert page.rect.contains(fitz.Rect(block[:4]))
                    for drawing in page.get_drawings():
                        r = drawing["rect"]
                        assert (
                            r.x0 >= 0
                            and r.y0 >= 0
                            and r.x1 <= page.rect.width + 0.01
                            and r.y1 <= page.rect.height + 0.01
                        )
                        if path.name.startswith("Sheets") and drawing["type"] == "s" and r.width > 50 * mm and r.height > 1:
                            assert (
                                abs(r.width / mm - 63) < 0.15
                                and abs(r.height / mm - 88) < 0.15
                            )
                            rects += 1
                    if path.name.startswith("Sheets"):
                        count = page.get_text().count("PocketfolioStudio")
                        assert "PERSONAL USE" not in page.get_text()
                        for draw in page.get_drawings():
                            if draw["type"] == "s" and draw["rect"].height > 80 * mm:
                                insert = page.get_text(clip=draw["rect"])
                                assert "PocketfolioStudio" in insert
                                assert not any(label in insert for label in
                                               ("DRAFT", "VERIFIED AGAINST", "PLACEHOLDER", "Placeholders"))
                        assert count == sum(
                            d["type"] == "s" and d["rect"].height > 80 * mm for d in page.get_drawings()
                        )
                    if path.name.startswith("Checklist"):
                        texts += page.get_text()
        assert rects == len(ids)
        missing = [k for k in ids if k not in texts]
        print(
            paper, g, len(ids), pages, "checklist mismatches", len(missing), missing[:1]
        )
        assert not missing
