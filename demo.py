"""Adapt the handoff's make_demo_pack.py output. Use only a generated directory."""

from pathlib import Path
from PIL import Image
import sqlite3, hashlib, json, sys, io


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pack(out, files, cat=None, fmt=1, part=1, date=1, test=True):
    m = dict(
        format=fmt,
        fixture=test,
        created=f"2026-01-{date:02}T00:00:00Z",
        pack_version=f"2026-01-{date:02}",
        catalog_sha256=cat or sha(files["catalog.sqlite"]),
        entries=[dict(path=k, size=len(v), sha256=sha(v)) for k, v in files.items()],
        total_bytes=sum(map(len, files.values())),
    )
    if fmt != 1:
        m.update(part=part, parts=2, pack_total_bytes=m["total_bytes"] + 10000000)
    b = json.dumps(m).encode()
    with open(out, "wb") as f:
        f.write(b"PAPACK01" + len(b).to_bytes(8, "little") + b)
        for v in files.values():
            f.write(v)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    d = sqlite3.connect(":memory:")
    sqlite3.connect((root / "catalog.sqlite").as_uri() + "?mode=ro", uri=True).backup(d)
    d.execute("update meta set value='1' where key='fixture'")
    files = {}
    for i, (k, p) in enumerate(
        d.execute("select image_id,file from images").fetchall()
    ):
        b = (root / p).read_bytes()
        if i % 13 == 0:
            s = io.BytesIO()
            Image.open(io.BytesIO(b)).save(s, "AVIF", speed=10)
            b = s.getvalue()
            p = p[:-3] + "avif"
        files[p] = b
        d.execute(
            "update images set file=?,bytes=?,sha256=? where image_id=?",
            (p, len(b), sha(b), k),
        )
    d.commit()
    pack(sys.argv[2], {"catalog.sqlite": d.serialize(), **files})
