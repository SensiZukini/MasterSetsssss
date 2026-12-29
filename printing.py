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
TEMPLATE = "8"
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


def scope_selections(data, o):
    if o["scope"] == "Both":
        yield "Printings", data
        art = data["artwork"]
        yield "Artwork", dict(art, portrait=data["portrait"]) if "portrait" in data else art
    else:
        yield o["scope"], data


LANGUAGE_LABELS = {"en": "English", "ja": "Japanese", "Both": "Combined"}


def language_selections(data, o):
    if o.get("lang") != "All":
        yield "", data, o
        return
    for lang, label in LANGUAGE_LABELS.items():
        selected = data if lang == "Both" else data["singleLanguages"][lang]
        if not any(not e.get("empty") for e in selected["entries"]):
            continue
        contents = [k for k in o["contents"]
                    if lang == "Both" or k not in ("Printing guide", "Calibration")]
        if lang != "Both" and "portrait" in data:
            selected = dict(selected, portrait=data["portrait"])
        yield label, selected, dict(o, lang=lang, contents=contents)


def editions(data, o):
    for language, group, options in language_selections(data, o):
        for label, selected, settings in scope_editions(group, options):
            kind = settings["contents"][0]
            if language and kind not in ("Printing guide", "Calibration"):
                label = kind + "-" + language + label[len(kind):]
            yield label, selected, settings


def scope_editions(data, o):
    """Share reference pages across styles and printer instructions across scopes."""
    papers = ["A4", "Letter"] if o["paper"] == "Both" else [o["paper"]]
    styles = ["Colour", "Grey", "Text"] if o["style"] == "All" else [o["style"]]
    for scope, selected in scope_selections(data, o):
        for paper in papers:
            for kind in o["contents"]:
                shared = kind in ("Printing guide", "Calibration")
                if shared and o["scope"] == "Both" and scope == "Artwork":
                    continue
                if kind == "Ink saver" and "Sheets" in o["contents"] and o["style"] == "All":
                    continue
                for style in styles if kind == "Sheets" else styles[:1]:
                    labels = []
                    if o["scope"] == "Both" and not shared:
                        labels.append("Master set" if scope == "Printings" else "Artwork")
                    if len(papers) > 1:
                        labels.append("US Letter" if paper == "Letter" else paper)
                    if kind == "Sheets" and len(styles) > 1:
                        labels.append({"Grey":"Greyscale", "Text":"Text only"}.get(style, style))
                    yield "-".join([kind, *labels]), selected, dict(
                        o, scope=scope, paper=paper, style=style, contents=[kind])


def export_pages(data, o):
    for label, selected, settings in editions(data, o):
        for part in pageset(selected, settings):
            yield label, selected, settings, part


def pageset(data, o):
    w, h, a, b, g, nx, ny, l, t = grid(o)
    items = data["entries"]
    live = [x for x in items if not x.get("empty")]
    def sections(rows):
        # Keep pocket numbers even when newly appended direct cards follow old cameos.
        groups = defaultdict(list)
        for entry in rows:
            groups[section(entry, o)].append(entry)
        if "Cameos" in groups:
            groups["Cameos"] = groups.pop("Cameos")
        yield from groups.values()

    for kind in o["contents"]:
        if kind in ["Cover", "Calibration", "Printing guide"]:
            yield kind, []
        if kind in ["Sheets", "Ink saver"]:
            for group in sections([e for e in items if not o["additions"] or e["new"]]):
                for i in range(0, len(group), nx * ny):
                    yield kind, group[i:i + nx * ny]
        if kind in ["Checklist", "Shopping"]:
            n = int((h - 75) / 10)
            for group in sections(live):
                if kind == "Shopping":
                    group = [e for e in group if not e["owned"]]
                    if not split_languages(o):
                        group.sort(key=lambda e:e["sid"])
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

    def tone(color):
        if o["style"] != "Grey":
            return color
        r, green, blue = bytes.fromhex(color[1:])
        return "#" + ("%02x" % round(.299*r + .587*green + .114*blue))*3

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
        c.setFillColor(tone(color))
        c.setFont("Folio", size)
        c.drawString(x * mm, (h - y) * mm, s)

    def box(x, y, u, v, color="#8598A3", fill=False):
        c.setLineWidth(0.38)
        c.setStrokeColor(tone(color))
        c.setFillColor(tone(color))
        c.rect(x * mm, (h - y - v) * mm, u * mm, v * mm, stroke=1, fill=fill)

    def line(x, y, u, v):
        c.setLineWidth(0.45)
        c.setStrokeColor(tone("#869AA6"))
        c.line(x * mm, (h - y) * mm, u * mm, (h - v) * mm)

    def card(x, y, e, plain):
        if o["cuts"] == "Outline":
            c.saveState()
            if g:
                c.setDash(1.4, 2.1)
            box(x, y, a, b, "#A2AEB3")
            c.restoreState()
        else:
            for dx, dy in [(0, 0), (a, 0), (0, b), (a, b)]:
                line(x + dx, y + dy, x + dx + (-3 if dx else 3), y + dy)
                line(x + dx, y + dy, x + dx, y + dy + (-3 if dy else 3))
        n = e["pos"]
        pocket = o["pockets"]
        accent = "#464646" if o["style"] == "Grey" else teal
        dark = "#192432"
        left = x + 2.4
        width = a - 4.8

        def rail(dx, dy, title, size, colour):
            c.saveState()
            c.translate((x + dx) * mm, (h - y - dy) * mm)
            c.rotate(90)
            c.setFont("Folio", size)
            c.setFillColor(tone(colour))
            c.drawString(0, 0, title)
            c.restoreState()

        # Keep attribution inside the trim, separate from the source scan.
        rail(a - .52, b - 2, "PocketfolioStudio", 3.6, "#BEC7CA")
        if e.get("empty"):
            text(left, y + 44, f"{n:04}   Reserved • removed", 10, width)
            return

        caption = e["caption"] if not plain and e["mode"] != "Exact" else ""
        footer = b - (23 if caption else 19)
        image = not plain and e["image"]
        if image:
            im, iw, ih = picture(
                tuple(lib["files"][e["image"]]), e["sha"], o["style"], o["quality"]
            )
            scale = min((a - 4) / iw, (b - 3) / ih)
            u, v = iw * scale, ih * scale
            c.drawImage(im, (x + (a - u) / 2) * mm,
                        (h - y - 1.5 - v) * mm, u * mm, v * mm)
            e["dpi"] = round(25.4 / scale)
            # Frost the bottom of the reference while keeping all four edges.
            c.saveState()
            c.setFillColorRGB(1, 1, 1)
            c.setFillAlpha(.935)
            c.rect((x + 2) * mm, (h - y - b + 1.45) * mm,
                   (a - 4) * mm, (b - footer - 1.45) * mm, stroke=0, fill=1)
            c.restoreState()
        else:
            text(left, y + 14, f"{n:04}", 18, width, accent)
            text(left, y + 30, e["name"], 13, width)
            text(left, y + 38, e["filters"]["rarity"] or "Personal binder", 9, width, grey)
            text(left, y + 44, e["filters"]["card_type"] or "", 8, width, grey)
            line(left, y + footer, left + width, y + footer)

        title = e["english"] or e["name"]
        if e["name"] != title:
            title += "   " + e["name"]
        z = y + footer + 3.6
        name_size = 8.6
        while name_size > 7 and fm.stringWidth(title, "Folio", name_size) > (width - 14) * mm:
            name_size -= .4
        text(left, z, title, name_size, width - 14, dark)
        text(left + width - 12.7, z, f"{n:04}", 7.2, 8.7, accent)
        box(left + width - 3.1, z - 2.6, 2.8, 2.8, accent, e["owned"])
        text(left, z + 3.9, f"{e['lang'].upper()}   {e['number']}   ·   {e['set']}", 7, width, grey)
        text(left, z + 7.7, e["printing"], 7, width, dark)
        if caption:
            text(left, z + 11.5, caption, 7, width, rust)
            z += 4
        pocket_label = f"P{(n-1)//pocket+1}  /  {(n-1)%pocket+1}"
        text(left, z + 11.5, e["artist"], 6.7, width - 15, grey)
        text(left + width - 14, z + 11.5, pocket_label, 6.5, 14, grey)
        if e["via"]:
            rail(a - .5, 47, "Cameo • " + e["via"], 4.8, accent)

    for kind, items in parts:
        tick()
        if kind in ["Sheets", "Ink saver"]:
            if items and max(l, t) >= 4:
                c.saveState()
                if l >= 4:
                    c.translate((l - 1.3) * mm, t * mm)
                    c.rotate(90)
                    span = h - 2*t
                else:
                    c.translate(l * mm, (h - t + 1.3) * mm)
                    span = w - 2*l
                c.setFillColor(tone(grey))
                c.setFont("Folio", 7)
                heading = section(items[0], o)
                sheet = f"{data['title']}    /    {heading}    •    {items[0]['pos']:04} – {items[-1]['pos']:04}"
                sheet += "    /    Placeholders    •    " + tag
                while fm.stringWidth(sheet, "Folio", 7) > span * mm:
                    sheet = sheet[1:]
                c.drawString(0, 0, sheet)
                c.restoreState()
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
                "F O L I O     /     " + kind.upper() + ("   /   " + section(items[0], o).upper() if items else "") + "     •     PERSONAL USE",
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
            if kind == "Printing guide":
                paper = "US Letter" if o["paper"] == "Letter" else "A4"
                box(15, 42, w-30, 24, "#EDF6F4", True)
                text(20, 52, f"{paper}    /    {w} × {h} mm    /    Portrait", 13, color=teal)
                text(20, 60, f"{nx} columns × {ny} rows     •     {a} × {b} mm inserts     •     {g} mm gap", 10)
                steps = [
                    ("Print a test page", f"Load {paper} paper and select the same size in the print dialog.",
                     "Use Actual size (100%), one page per sheet, single-sided. Turn off Fit and borderless scaling."),
                    ("Measure before printing the stack", "Measure the line below from end to end. It should be exactly 100 mm.",
                     f"Check a test insert measures {a} mm wide and {b} mm tall. If it differs, check scaling."),
                    ("Check the edges", f"The grid leaves {l:.2f} mm on each side and {t:.2f} mm above and below.",
                     "If your printer clips a cut mark, increase the margin in Folio and export again."),
                    ("Cut the inserts", "Follow the outlines." if o["cuts"] == "Outline" else "Use a ruler to join matching corner marks.",
                     "Cut rows first, then individual inserts. " + (f"Trim away the {g} mm gaps." if g else "Adjacent inserts share a cut.")),
                    ("File in pocket order", f"Use the page and pocket numbers on each insert for your {o['pockets']}-pocket binder.",
                     "These are reference inserts. A labelled stand-in may show a different printing."),
                ]
                for i, (title, first, second) in enumerate(steps):
                    y = 81 + 31*i + (14 if i > 1 else 0)
                    text(15, y, f"0{i+1}", 12, color=teal)
                    text(28, y, title, 12)
                    text(28, y+8, first)
                    text(28, y+14, second)
                line(28, 136, 128, 136)
                for x in (28, 128):
                    line(x, 133, x, 139)
                text(133, 137, "100 mm", 10, color=teal)
            elif kind == "Calibration":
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
                if data.get("portrait") and o["style"] != "Text":
                    portrait = io.BytesIO(base64.b64decode(data["portrait"]))
                    badge = ImageReader(Image.open(portrait).convert("L") if o["style"] == "Grey" else portrait)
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
                    text(15, 42, "Cameos • sources shown beside each entry", 7, color=rust)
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
    for label, selected, settings in editions(data, o):
        parts = list(pageset(selected, settings))
        for start in range(0, len(parts), 60):
            name = f"{label}-{start//60+1:03}.pdf"
            tmp = folder / (name + ".tmp")
            pdf(tmp, lib, selected, settings, parts[start : start + 60], tick)
            tmp.rename(folder / name)
            counts[label] += len(parts[start : start + 60])
    low_resolution = []
    for language, group, options in language_selections(data, o):
        for scope, selected in scope_selections(group, options):
            suffix = ("-" + language if language else "") + ("-" + scope if o["scope"] == "Both" else "")
            write_lists(folder, selected, options, suffix)
            low_resolution.extend(e["pos"] for e in selected["entries"] if e.get("dpi", 300) < 300)
    for f in folder.iterdir():
        with f.open("rb") as h:
            outputs[f.name] = hashlib.file_digest(h, "sha256").hexdigest()
    meta = dict(
        {k: v for k, v in data.items() if k != "portrait"},
        settings=o,
        catalog=lib["catalog_sha256"],
        snapshot=lib["created"],
        status=status(data, lib),
        version="1.4",
        template=TEMPLATE,
        pages=counts,
        fingerprint=fp,
        outputs=outputs,
        low_resolution=low_resolution,
    )
    (folder / "manifest.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf8"
    )
    return meta


def write_lists(folder, data, o, suffix):
    if "Shopping" in o["contents"]:
        csvfile(
            folder / ("Shopping" + suffix + ".csv"),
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
                    key=lambda e: 0 if split_languages(o) else (bool(e["via"]), e["sid"]),
                )
            ],
        )
    if "Checklist" in o["contents"]:
        live = [e for e in data["entries"] if not e.get("empty")]
        csvfile(folder / ("By set" + suffix + ".csv"), [
            ["Section","Set","Language","Position","Number","Name","Printing","Picture","Shows","Card","Variant","Other printings"],
            *[["Cameo "+e["via"] if e["via"] else section(e, o), e["set"], e["lang"], e["pos"],
               e["number"], e["name"], e["printing"], e["mode"], e["caption"], e["card"],
               e["variant"], " | ".join(e.get("others", []))]
              for e in sorted(live, key=lambda e:(bool(e["via"]),e["lang"] if split_languages(o) else "",e["sid"],e["pos"]))]
        ])
