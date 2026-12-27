"""Trace a deterministic generated sample through source SQLite, raw bytes, manifest and PDF."""

import fitz, os, io, json, hashlib, sqlite3
from pathlib import Path
from PIL import Image
from reportlab.lib.units import mm

with open(os.environ.get("FOLIO_DEMO", "/tmp/demo.papack"), "rb") as f:
    f.read(8)
    manifest = json.loads(f.read(int.from_bytes(f.read(8), "little")))
    positions = {}
    for entry in manifest["entries"]:
        positions[entry["path"]] = f.tell()
        if entry["path"] == "catalog.sqlite":
            d = sqlite3.connect(":memory:")
            d.deserialize(f.read(entry["size"]))
        else:
            f.seek(entry["size"], 1)
    seen = set()
    modes = set()
    for folder in sorted((Path(os.environ["FOLIO_HOME"]) / "Exports").iterdir()):
        meta = json.loads((folder / "manifest.json").read_text("utf8"))
        with fitz.open(folder / "Sheets-001.pdf") as doc:
            for j, e in enumerate(meta["entries"]):
                if e["id"] in seen or len(seen) >= 60:
                    continue
                name, number, vname, im, exact, card = d.execute(
                    "select c.name,coalesce(c.number,c.local_id),v.name,v.image_id,v.image_exact,c.image_id from cards c join variants v on c.id=v.card_id where c.id=? and v.id=?",
                    json.loads(e["id"]),
                ).fetchone()
                path, digest, n = d.execute(
                    "select file,sha256,bytes from images where image_id=?",
                    (im if exact else card,),
                ).fetchone()
                assert e["sha"] == digest
                f.seek(positions[path])
                raw = f.read(n)
                assert hashlib.sha256(raw).hexdigest() == digest
                source = Image.open(io.BytesIO(raw))
                out = io.BytesIO()
                source.convert("RGB").save(out, "JPEG", quality=93)
                page = doc[j // 9]
                x = 8.5 + j % 3 * 65
                y = 14.5 + j % 9 // 3 * 90
                r = fitz.Rect(x * mm, y * mm, (x + 63) * mm, (y + 88) * mm)
                txt = page.get_text(clip=r)
                if not all(z in txt for z in (name, number, vname)):
                    continue
                refs = [
                    z["xref"]
                    for z in page.get_image_info(xrefs=True)
                    if r.contains(fitz.Rect(z["bbox"]))
                ]
                assert (
                    len(refs) == 1
                    and doc.extract_image(refs[0])["image"] == out.getvalue()
                )
                seen.add(e["id"])
                modes.add((e["mode"], e["lang"], source.format))
        if len(seen) >= 60:
            break
    print(len(seen), modes)
    assert len(seen) >= 30
