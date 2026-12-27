"""Read-only pack access. Format reference Pocket Archive (see PocketArchive-LICENSE)."""

import os, json, hashlib, sqlite3, datetime, re, tempfile, shutil
from pathlib import Path
from contextlib import closing

root = Path(os.environ.get("FOLIO_HOME", Path.home() / "Card Folio")).resolve()
root.mkdir(exist_ok=True, parents=True)


def state():
    d = sqlite3.connect(root / "library.sqlite", timeout=30)
    d.execute("create table if not exists kv(k text primary key,v text)")
    return d


def get(k, default=None):
    with closing(state()) as d:
        row = d.execute("select v from kv where k=?", (k,)).fetchone()
        return json.loads(row[0]) if row else default


def put(k, v):
    with closing(state()) as d, d:
        d.execute("replace into kv values(?,?)", (k, json.dumps(v, ensure_ascii=False)))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def stamp(p):
    s = Path(p).stat()
    return [s.st_size, s.st_mtime_ns, s.st_ctime_ns]


class PackProblems(ValueError):
    """All unreadable pack manifests from a single scan."""

    def __init__(self, problems, can_retry):
        self.problems = problems
        self.can_retry = can_retry
        super().__init__("Folder check stopped. " + "\n".join(problems))


def manifest(p):
    sig = stamp(p)
    with open(p, "rb") as f:
        h = f.read(16)
        check(h, "Empty file (0 bytes). Download this pack again.")
        if h.startswith(b"PK\x03\x04"):
            raise ValueError("This is a ZIP archive. Extract its contents to a separate folder first.")
        if h.lower().lstrip().startswith((b"<!doctype", b"<html", b"<?xml")):
            raise ValueError("This is a web response. Download the original binary pack.")
        if h.startswith(b"version https://"):
            raise ValueError("Possible Git LFS pointer. Download the actual file.")
        check(len(h) == 16, f"Only {len(h)} of 16 header bytes present. Finish downloading this pack.")
        check(h[:8] == b"PAPACK01", "Unrecognized file signature " + h[:8].hex(" ") + ". Expected PAPACK01. Check the source file and format.")
        n = int.from_bytes(h[8:], "little")
        check(0 < n < 200000000, f"Unsupported file index length ({n:,} bytes). Check the pack version.")
        check(n + 16 <= sig[0], f"Incomplete file index. Need {n+16:,} bytes but found {sig[0]:,}. Finish downloading this pack.")
        m = json.loads(f.read(n).decode())
    fmt = m["format"]
    a = m.get("part", 1)
    b = m.get("parts", 1)
    check(
        all(type(x) == int for x in [fmt, a, b, m["total_bytes"]])
        and fmt in (1, 2, 3)
        and 1 <= a <= b <= 99
        and (fmt == 1) == (b == 1),
        "Invalid format or part",
    )
    check(
        type(m["fixture"]) == bool
        and re.fullmatch("[0-9a-f]{64}", m["catalog_sha256"]),
        "Invalid catalog details",
    )
    offset = n + 16
    idx = {}
    for e in m.pop("entries"):
        k, s, v = e["path"], e["size"], e["sha256"]
        check(
            not any(x in k for x in ["\\", ":", "\0"])
            and all(x not in ("", ".", "..") for x in k.split("/"))
            and k not in idx,
            "Unsafe or duplicate path",
        )
        check(
            type(s) == int and s >= 0 and re.fullmatch("[0-9a-f]{64}", v),
            "Invalid entry",
        )
        idx[k] = (v, [str(p), offset, s])
        offset += s
    check(offset == sig[0], f"Expected {offset:,} bytes but found {sig[0]:,}. Check the download.")
    check(offset == n + 16 + m["total_bytes"], "File index and declared payload sizes disagree.")
    check(
        ("catalog.sqlite" in idx) == (a == 1)
        and (
            a != 1
            or (
                next(iter(idx)) == "catalog.sqlite"
                and idx["catalog.sqlite"][0] == m["catalog_sha256"]
            )
        ),
        "Invalid catalog position",
    )
    m.update(path=str(p), sig=sig)
    return m, idx


def stream(loc, digest, out=None):
    p, o, s = loc
    h = hashlib.sha256()
    with open(p, "rb") as f:
        f.seek(o)
        while s:
            b = f.read(min(s, 1048576))
            check(b, "Truncated pack")
            s -= len(b)
            h.update(b)
            if out:
                out.write(b)
    check(h.hexdigest() == digest, "Checksum failed in " + p)


def db(lib):
    d = sqlite3.connect(
        (root / (lib["catalog_sha256"] + ".sqlite")).as_uri() + "?immutable=1&mode=ro",
        uri=True,
    )
    d.execute("pragma trusted_schema=off")
    d.execute("pragma query_only=on")
    return d


def scan(folder, test=False, progress=lambda x: None, exclude=None):
    directory = Path(folder).expanduser().resolve()
    check(directory.is_dir(), "Choose a folder on a connected drive.")
    paths = sorted(p for p in directory.rglob("*") if p.suffix.lower()==".papack")
    problems, ignored = [], []
    check(paths, "No .papack files found")
    allpacks = []
    candidates = []
    have = {}
    for path in paths:
        progress("Reading " + path.name)
        relative = str(path.relative_to(directory))
        try:
            if path.name.startswith("._"):
                with path.open("rb") as f:
                    if f.read(4) == b"\x00\x05\x16\x07":
                        ignored.append(relative)
                        continue  # Confirmed AppleDouble metadata, not a pack.
            m, index = manifest(path)
            created = datetime.datetime.fromisoformat(m["created"])
            check(created.tzinfo is not None, "The creation date needs a time zone.")
        except (OSError, ValueError, TypeError, KeyError, OverflowError, AttributeError, RecursionError) as exc:
            problems.append(f"{relative} — {exc}")
            continue
        allpacks.append(m)
        check(
            test or not m["fixture"],
            "Fixture detected. Enable test mode for generated data.",
        )
        if "catalog.sqlite" in index:
            candidates.append(
                (
                    created,
                    m,
                    index["catalog.sqlite"][1],
                )
            )
        for k, (sha, loc) in index.items():
            have[k, sha] = loc
    if problems and (not candidates or problems != exclude):
        raise PackProblems(problems, bool(candidates))
    check(candidates, "Part 1 is needed for the catalog. No readable catalog was found.")
    date, latest, loc = max(candidates, key=lambda x: x[0])
    check(
        len({m["catalog_sha256"] for t, m, l in candidates if t == date}) == 1,
        "Newest catalogs tied. Separate the folders and try again.",
    )
    primary = manifest(latest["path"])[1] if latest["format"] != 3 else {}
    lib = dict(
        latest,
        folder=str(Path(folder).resolve()),
        packs=allpacks,
        excluded=problems,
        metadata_files=ignored,
        test=test,
        files={},
        missing=[],
    )
    digest = lib["catalog_sha256"]
    dest = root / (digest + ".sqlite")
    if dest.exists():
        with open(dest, "rb") as f:
            check(
                hashlib.file_digest(f, "sha256").hexdigest() == digest,
                "Local catalog damaged",
            )
        stream(loc, digest)
    else:
        check(
            shutil.disk_usage(root).free > loc[2] + 1048576, "Insufficient disk space"
        )
        tmp = dest.with_suffix(".partial")
        with tmp.open("wb") as out:
            stream(loc, digest, out)
        tmp.replace(dest)
    with closing(db(lib)) as d:
        check(
            d.execute("select value from meta where key='schema_version'").fetchone()
            == ("1",),
            "Unsupported catalog. Requires schema version 1.",
        )
        check(
            test
            or d.execute("select value from meta where key='fixture'").fetchone()
            != ("1",),
            "Enable test mode for fixtures",
        )
        tables = {
            t for t, in d.execute("select name from sqlite_master where type='table'")
        }
        need = list(d.execute("select file,sha256,bytes from images"))
        if "pack_files" in tables:
            need += list(d.execute("select file,sha256,bytes from pack_files"))
        lib["counts"] = {
            t: d.execute("select count(*) from " + t).fetchone()[0]
            for t in ["cards", "variants", "species", "artists", "sets", "images"]
        }
        if "pack_files" not in tables and "artwork" in {r[1] for r in d.execute("pragma table_info(species)")}:
            for m in allpacks:
                if m["catalog_sha256"] == digest and m["path"] != lib["path"]:
                    primary.update(manifest(m["path"])[1])
            for (k,) in d.execute(
                "select artwork from species where artwork is not null"
            ):
                if k in primary:
                    v, loc = primary[k]
                    need.append((k, v, loc[2]))
    key = "verified-" + hashlib.sha256(json.dumps(allpacks).encode()).hexdigest()
    start = get(key, 0)
    for i, (k, v, s) in enumerate(need):
        if k.startswith("scanner/"):
            continue
        if i % 100 == 0:
            progress(f"Checking {i:,} / {len(need):,}")
            if i > start:
                put(key, i)
        if (k, v) not in have:
            lib["missing"].append(k)
            continue
        location = have[k, v]
        check(s == location[2], "Catalog size mismatch " + k)
        if i >= start:
            stream(location, v)
        lib["files"][k] = location
    used = {l[0] for l in lib["files"].values()} | {lib["path"]}
    lib["unused"] = [m["path"] for m in allpacks if m["path"] not in used]
    lib["sources"] = {m["path"]: m["sig"] for m in allpacks if m["path"] in used}
    online(lib)
    put(key, 0)
    return lib


def online(lib):
    for p, s in lib["sources"].items():
        check(
            Path(p).exists() and stamp(p) == s,
            "Drive disconnected or file changed. Locate folder again: " + p,
        )


def starter():
    """Create only the reference species tables for an empty, offline library."""
    raw = Path(__file__).with_name("species.json").read_bytes()
    d = sqlite3.connect(":memory:")
    d.executescript("""
        create table species(dex integer primary key,name_en,name_ja,family_id,evolves_from,artwork);
        create table sets(id,name,language,card_count);
        create table cards(id,set_id);
        create table variants(card_id,id);
        create table artists(id,name);
        create table card_species(card_id,dex);
        create table card_artists(card_id,artist_id);
        create table images(image_id,file,sha256);
    """)
    d.executemany("insert into species values(?,?,?,?,?,null)", json.loads(raw))
    d.commit()
    payload = d.serialize()
    d.close()
    digest = hashlib.sha256(payload).hexdigest()
    dest = root / (digest + ".sqlite")
    if not dest.exists():
        tmp = dest.with_suffix(".partial")
        tmp.write_bytes(payload)
        tmp.replace(dest)
    return dict(
        starter=True,
        created="Species directory",
        pack_version="Starter",
        catalog_sha256=digest,
        packs=[],
        files={},
        path="Offline Pokédex",
        missing=[],
        sources={},
        test=False,
        fixture=False,
        unused=[],
        counts=dict(
            species=len(json.loads(raw)),
            cards=0,
            images=0,
            variants=0,
            sets=0,
            artists=0,
        ),
    )
