from rules import *
import base64
import io, csv, math, functools
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader

font = TTFont("Folio", str(Path(__file__).with_name("Print.ttf")))
fm.registerFont(font)
ink = "#142C40"
teal = "#006962"
grey = "#42576A"
rust = "#9B4228"
credits = "Card data from CardCorpus (cardcorpus.com), CC BY 4.0  •  TCGdex (MIT)  •  PokéAPI (BSD-3)"


def csvfile(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(
            [
                (
                    "'" + x
                    if isinstance(x, str)
                    and x.startswith(("=", "+", "-", "@", "\t", "\r"))
                    else x
                )
                for x in row
            ]
            for row in rows
        )


def grid(o):
    w, h = (210, 297) if o["paper"] == "A4" else (215.9, 279.4)
    a, b = (62, 87) if o["reduce"] else (63, 88)
    g, m = o["gap"], o["margin"]
    check(0 <= g <= 25 and 0 <= m <= 50, "Check gap and margin")
    nx = int((w - 2 * m + g) / (a + g))
    ny = int((h - 2 * m + g) / (b + g))
    return (
        w,
        h,
        a,
        b,
        g,
        nx,
        ny,
        (w - nx * a - (nx - 1) * g) / 2,
        (h - ny * b - (ny - 1) * g) / 2,
    )


def pageset(data, o):
    w, h, a, b, g, nx, ny, l, t = grid(o)
    items = data["entries"]
    live = [x for x in items if not x.get("empty")]
    def sections(rows):
        # Keep pocket numbers even when newly appended direct cards follow old cameos.
        for cameo in (False, True):
            yield [e for e in rows if bool(e.get("via")) == cameo]

    for kind in o["contents"]:
        if kind in ["Cover", "Calibration"]:
            yield kind, []
        if kind in ["Sheets", "Ink saver"]:
            for group in sections([e for e in items if not o["additions"] or e["new"]]):
                for i in range(0, len(group), nx * ny):
                    yield kind, group[i:i + nx * ny]
        if kind in ["Checklist", "Shopping"]:
            n = int((h - 75) / 10)
            for group in sections(live):
                if kind == "Shopping":
                    group = sorted((e for e in group if not e["owned"]), key=lambda e:e["sid"])
                for i in range(0, len(group), n):
                    yield kind, group[i:i + n]


@functools.lru_cache(maxsize=12)
def picture(loc, digest, style, quality):
    f = io.BytesIO()
    check(loc[2] < 40000000, "Picture too large")
    stream(loc, digest, f)
    with Image.open(f) as im:
        check(im.width * im.height < 32000000, "Picture too large")
        im.thumbnail((900, 1200) if quality == "Fine" else (340, 460))
        out = io.BytesIO()
        im.convert("L" if style == "Grey" else "RGB").save(
            out, "JPEG", quality=93 if quality == "Fine" else 78
        )
        return ImageReader(out), im.width, im.height


def status(data, lib):
    return (
        "DRAFT" if data["issues"] else "VERIFIED AGAINST CATALOG " + lib["pack_version"]
    )


def pdf(path, lib, data, o, parts, tick=lambda: None, preview=False):
    w, h, a, b, g, nx, ny, l, t = grid(o)
    c = Canvas(
        str(path), pagesize=(w * mm, h * mm), initialFontName="Folio", pageCompression=1
    )
    c.setTitle(data["title"])
    tag = "PREVIEW" if preview else status(data, lib)
    total = sum(data["languages"].values())

    def text(x, y, s, size=9, width=0, color=ink):
        s = " ".join(str(s).split())
        width = (width or w - x - 14) * mm
        if fm.stringWidth(s, "Folio", size) > width:
            while s and fm.stringWidth(s + "…", "Folio", size) > width:
                s = s[:-1]
            s += "…"
        for ch in s:
            if ord(ch) not in font.face.charToGlyph:
                raise ValueError("Missing print glyph " + ch)
        c.setFillColor(color)
        c.setFont("Folio", size)
        c.drawString(x * mm, (h - y) * mm, s)

    def box(x, y, u, v, color="#8598A3", fill=False):
        c.setLineWidth(0.38)
        c.setStrokeColor(color)
        c.setFillColor(color)
        c.rect(x * mm, (h - y - v) * mm, u * mm, v * mm, stroke=1, fill=fill)

    def line(x, y, u, v):
        c.setLineWidth(0.45)
        c.setStrokeColor("#869AA6")
        c.line(x * mm, (h - y) * mm, u * mm, (h - v) * mm)

    def card(x, y, e, plain):
        if o["cuts"] == "Outline":
            box(x, y, a, b)
        else:
            for dx, dy in [(0, 0), (a, 0), (0, b), (a, b)]:
                line(x + dx, y + dy, x + dx + (-3 if dx else 3), y + dy)
                line(x + dx, y + dy, x + dx, y + dy + (-3 if dy else 3))
        n = e["pos"]
        p = o["pockets"]

        def label(z, s, size=8, color=ink, width=a - 6):
            text(x + 3, y + z, s, size, width, color)

        label(
            5,
            f"PLACEHOLDER  {n:04}  •  P{(n-1)//p+1}  Pocket {(n-1)%p+1}  •  Personal use",
            7,
            teal,
        )
        if e.get("empty"):
            label(44, "Reserved • removed", 11)
            label(84, tag, 7, teal)
            return
        label(
            11,
            e["name"]
            + (" / " + e["english"] if e["lang"] == "ja" and e["english"] and e["english"] != e["name"] else ""),
            10,
        )
        label(16, e["lang"].upper() + "   " + e["number"] + "   " + e["set"], 8, grey)
        if not plain and e["image"]:
            im, iw, ih = picture(
                tuple(lib["files"][e["image"]]), e["sha"], o["style"], o["quality"]
            )
            scale = min((a - 6) / iw, 44 / ih)
            u, v = iw * scale, ih * scale
            c.drawImage(
                im, (x + (a - u) / 2) * mm, (h - y - 40 - v / 2) * mm, u * mm, v * mm
            )
            e["dpi"] = round(25.4 / scale)
        else:
            line(x + 3, y + 20, x + a - 3, y + 20)
            label(37, e["filters"]["rarity"] or "Personal binder", 9)
            label(45, e["filters"]["card_type"] or "", 8, grey)
        label(66, (e["caption"] or "Exact printing") if not plain else "Text only", 8, rust)
        s = e["printing"]
        cut = len(s)
        while cut and fm.stringWidth(s[:cut], "Folio", 8.5) > (a - 6) * mm:
            cut -= 1
        if cut < len(s) and s.rfind(" ", 0, cut) > cut // 2:
            cut = s.rfind(" ", 0, cut)
        label(71, s[:cut], 8.5)
        label(75, s[cut:], 8.5)
        label(80, e["artist"], 7.5, grey, a - 21)
        box(x + a - 16, y + 77, 3, 3, ink, e["owned"])
        text(x + a - 12, y + 80, "Owned", 7, 11)
        label(
            84,
            ("Cameo " + e["via"] if e["via"] else "")
            + "  "
            + tag,
            7,
            teal,
        )

    for kind, items in parts:
        tick()
        if kind in ["Sheets", "Ink saver"]:
            for j, e in enumerate(items):
                if not o["additions"] or e["new"]:
                    card(
                        l + j % nx * (a + g),
                        t + j // nx * (b + g),
                        e,
                        kind == "Ink saver" or o["style"] == "Text",
                    )
        else:
            text(
                15,
                16,
                "F O L I O     /     " + kind.upper() + ("   /   CAMEOS" if items and items[0].get("via") else "") + "     •     PERSONAL USE",
                9,
                color=teal,
            )
            text(15, 28, data["title"], 18)
            line(15, 33, w - 15, 33)
            text(
                15,
                h - 11,
                tag + "    /    " + lib["catalog_sha256"][:12] + "    /    " + credits,
                7,
                color=grey,
            )
            if kind == "Calibration":
                text(15, 46, "Print at 100% / Actual size. Turn off Fit to page.", 13)
                line(20, 70, 120, 70)
                for i in range(101):
                    line(20 + i, 70, 20 + i, 70 - (6 if i % 10 == 0 else 3))
                text(20, 78, "100 mm")
                box(20, 95, 50, 50, ink)
                box(95, 95, 63, 88, ink)
                text(20, 153, "50 × 50 mm")
                text(95, 191, "63 × 88 mm")
                text(
                    15,
                    212,
                    "Measure both axes before cutting. Single-sided • no backs. Images fit within their frame, uncropped.",
                )
            elif kind == "Cover":
                if data.get("portrait"):
                    badge = ImageReader(io.BytesIO(base64.b64decode(data["portrait"])))
                    c.drawImage(
                        badge,
                        (w - 55) * mm,
                        (h - 78) * mm,
                        38 * mm,
                        38 * mm,
                        preserveAspectRatio=True,
                    )
                    text(
                        w - 55,
                        82,
                        data["portraitSource"] + " • species art",
                        7,
                        40,
                        grey,
                    )
                text(15, 51, tag, 14, w - 76, color=rust if data["issues"] else teal)
                text(
                    15,
                    62,
                    lib["created"] + "    /    " + Path(lib["path"]).name,
                    9,
                    w - 76,
                )
                text(
                    15,
                    83,
                    f"{total} positions     /     {data['printings']} printings",
                    17,
                )

                def summary(z):
                    return "    ".join(f"{k} {v}" for k, v in z.items())

                lines = [
                    summary(data["languages"]),
                    data["rule"],
                    data["note"],
                    "Excluded   " + summary(data["excluded"]),
                    "Files   "
                    + str(len(lib["files"]))
                    + " checked, "
                    + str(len(lib["missing"]))
                    + " missing",
                    "Pictures   "
                    + summary(data["pictures"])
                    + f"     /     Cameos {data.get('cameos',0)}",
                    "Review   " + (", ".join(data["issues"][:4]) or "No pending issues")
                    + (" • see manifest for all findings" if len(data["issues"])>4 else ""),
                    "Artwork uses the first exact picture in sort order, then a labelled reference, then text.",
                    (
                        "Draft additions from Pokémon TCG data / Scrydex. Set images do not identify a printing."
                        if any(
                            str(x.get("card", "")).startswith("online/en/")
                            for x in data["entries"]
                        )
                        else "Other printings and picture gaps are listed in manifest.json."
                    ),
                    "This catalog describes one source snapshot. It cannot establish every card ever printed.",
                    "Personal-use placeholders only. Print single-sided at Actual size.",
                    credits,
                ]
                y = 96
                for s in lines:
                    while fm.stringWidth(s, "Folio", 10) > (w - 30) * mm and y < 120:
                        cut = 1
                        while fm.stringWidth(s[: cut + 1], "Folio", 10) < (w - 30) * mm:
                            cut += 1
                        text(15, y, s[:cut], 10)
                        s = s[cut:]
                        y += 6
                    text(15, y, s, 10)
                    y += 9
            else:
                shopping = kind == "Shopping"
                text(15, 38, data["rule"], 8)
                if items and items[0].get("via"):
                    text(15, 42, "Documented cameos • community or same-painting evidence", 7, color=rust)
                text(
                    15,
                    h - 17,
                    "Excluded   "
                    + "    ".join(f"{k} {v}" for k, v in data["excluded"].items()),
                    7,
                )
                text(
                    15,
                    h - 21,
                    "This source snapshot cannot establish every card ever printed.",
                    7,
                )
                totals = Counter(
                    r["sid"]
                    for r in data["entries"]
                    if not r.get("empty") and (not shopping or not r["owned"])
                )
                text(
                    15,
                    45,
                    f"{sum(not r['owned'] for r in data['entries'] if not r.get('empty')) if shopping else total} entries     /     position    •    set    •    number    •    name    •    printing",
                    8,
                    120,
                    teal,
                )
                if shopping:
                    text(137, 45, "Condition       Price       Notes", 8)
                for j, e in enumerate(items):
                    y = 52 + 10 * j
                    box(15, y - 3, 3, 3, ink, e["owned"])
                    text(
                        20,
                        y,
                        f"{e['pos']:04}   {e['set']} ({totals[e['sid']]})   {e['lang'].upper()}   {e['number']}    {e['name']}   {e['printing']}",
                        8,
                        113 if shopping else w - 36,
                    )
                    text(
                        20,
                        y + 3.7,
                        e["id"] + (("   Cameo • " + e["via"]) if e["via"] else ""),
                        6.5,
                        113 if shopping else w - 36,
                        grey,
                    )
                    line(15, y + 5, w - 15, y + 5)
                    if shopping:
                        for u in [136, 155, 169]:
                            line(u, y - 4, u, y + 5)
        c.showPage()
    c.save()
    reader = PdfReader(str(path))
    check(len(reader.pages) == len(parts) > 0, "Page count failed")
    for page in reader.pages:
        check(
            abs(float(page.mediabox.width) / mm - w) < 0.01
            and abs(float(page.mediabox.height) / mm - h) < 0.01
            and page.get_contents().get_data(),
            "Page validation failed",
        )


def build(folder, lib, data, o, fp, tick=lambda: None):
    online(lib)
    folder.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    outputs = {}
    for kind in o["contents"]:
        parts = list(pageset(data, dict(o, contents=[kind])))
        for start in range(0, len(parts), 60):
            name = f"{kind}-{start//60+1:03}.pdf"
            tmp = folder / (name + ".tmp")
            pdf(tmp, lib, data, o, parts[start : start + 60], tick)
            tmp.rename(folder / name)
            counts[kind] += len(parts[start : start + 60])
    if "Shopping" in o["contents"]:
        csvfile(
            folder / "Shopping.csv",
            [
                [
                    "Position",
                    "Card",
                    "Printing",
                    "Cameo source",
                    "Set",
                    "Name",
                    "Condition",
                    "Price",
                    "Notes",
                ]
            ]
            + [
                [
                    e["pos"],
                    e["card"],
                    e["variant"],
                    e["via"],
                    e["set"],
                    e["name"],
                    "",
                    "",
                    "",
                ]
                for e in sorted(
                    (
                        e
                        for e in data["entries"]
                        if not e.get("empty") and not e["owned"]
                    ),
                    key=lambda e: (bool(e["via"]), e["sid"]),
                )
            ],
        )
    if "Checklist" in o["contents"]:
        live = [e for e in data["entries"] if not e.get("empty")]
        csvfile(folder / "By set.csv", [
            ["Section","Set","Language","Position","Number","Name","Printing","Picture","Shows","Card","Variant","Other printings"],
            *[["Cameo "+e["via"] if e["via"] else "Main", e["set"], e["lang"], e["pos"],
               e["number"], e["name"], e["printing"], e["mode"], e["caption"], e["card"],
               e["variant"], " | ".join(e.get("others", []))]
              for e in sorted(live, key=lambda e:(bool(e["via"]),e["sid"],e["pos"]))]
        ])
    for f in folder.iterdir():
        with f.open("rb") as h:
            outputs[f.name] = hashlib.file_digest(h, "sha256").hexdigest()
    meta = dict(
        {k: v for k, v in data.items() if k != "portrait"},
        settings=o,
        catalog=lib["catalog_sha256"],
        snapshot=lib["created"],
        status=status(data, lib),
        version="1.0",
        template="4",
        pages=counts,
        fingerprint=fp,
        outputs=outputs,
        low_resolution=[e["pos"] for e in data["entries"] if e.get("dpi", 300) < 300],
    )
    (folder / "manifest.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf8"
    )
    return meta
