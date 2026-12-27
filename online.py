"""Optional public downloads. No pack or personal metadata sent."""

import concurrent.futures, io, json, hashlib, re, urllib.request, time
from pathlib import Path
from PIL import Image
from packs import root, check
from collections import defaultdict

index = json.loads(Path(__file__).with_name("portraits.json").read_text())
cache = root / "Pictures"
cache.mkdir(exist_ok=True)


def fetch(url, accept="*/*"):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(
                urllib.request.Request(
                    url, headers={"User-Agent": "Folio/1.0 local card binder", "Accept": accept}
                ),
                timeout=18,
            ) as f:
                data = f.read(15000001)
                check(len(data) <= 15000000, "Download too large")
                return data
        except Exception:
            if attempt == 2:
                raise
            time.sleep(0.7 * (attempt + 1))


def decode(raw, size=190):
    with Image.open(io.BytesIO(raw)) as im:
        check(im.width * im.height < 18000000, "Unexpected picture size")
        im.thumbnail((size, size))
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        out = io.BytesIO()
        bg.save(out, "JPEG", quality=91)
        return out.getvalue()


def portrait(i):
    target = cache / f"dex-{int(i)}.jpg"
    if target.exists():
        try:
            decode(target.read_bytes())
            return
        except Exception:
            pass
    expected = index["files"].get(str(i))
    for version in ["master", index["revision"]]:
        raw = fetch(
            f"https://raw.githubusercontent.com/PokeAPI/sprites/{version}/sprites/pokemon/other/official-artwork/{int(i)}.png"
        )
        if (
            not expected
            or hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            == expected
        ):
            break
    else:
        raise ValueError("Artwork changed")
    temp = target.with_suffix(".tmp")
    temp.write_bytes(decode(raw, 475))
    temp.replace(target)


def fill(ids, progress=print):
    bad = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        pending = {pool.submit(portrait, i): i for i in ids}
        for n, f in enumerate(concurrent.futures.as_completed(pending), 1):
            try:
                f.result()
            except Exception as e:
                bad[pending[f]] = str(e)
            if n % 20 == 0:
                progress(f"Checking artwork {n} / {len(ids)}")
    (root / "Portrait-errors.json").write_text(json.dumps(bad))
    return bad


if __name__ == "__main__":
    print(len(fill(list(index["files"]))))


base = "https://raw.githubusercontent.com/PokemonTCG/pokemon-tcg-data/master/"


def catalog_sets():
    sets = json.loads(fetch(base + "sets/en.json"))
    today = time.strftime("%Y/%m/%d", time.gmtime())
    return sorted(
        [
            s
            for s in sets
            if s["releaseDate"] <= today and re.fullmatch("[a-zA-Z0-9._-]+", s["id"])
        ],
        key=lambda s: s["releaseDate"],
        reverse=True,
    )


def card_pic(r):
    id = r["id"]
    check(re.fullmatch(r"[A-Za-z0-9.\-_]+", id), "Bad card id")
    target = cache / ("card-" + id + ".jpg")
    if target.exists():
        try:
            prior = target.read_bytes()
            decode(prior)
            return hashlib.sha256(prior).hexdigest()
        except Exception:
            pass
    data = decode(fetch("https://images.scrydex.com/pokemon/" + id + "/large"), 1250)
    temp = target.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(target)
    return hashlib.sha256(target.read_bytes()).hexdigest()


def latest(progress, chosen=None):
    progress("Checking public English releases…")
    s = chosen or catalog_sets()[0]
    check(re.fullmatch("[a-zA-Z0-9._-]+", s["id"]), "Bad set id")
    rows = json.loads(fetch(base + "cards/en/" + s["id"] + ".json"))
    check(
        rows and len({r["id"] for r in rows}) == len(rows), "Empty or duplicate update"
    )
    cards = [
        {
            k: r.get(k)
            for k in [
                "name",
                "artist",
                "supertype",
                "number",
                "id",
                "rarity",
                "nationalPokedexNumbers",
            ]
        }
        for r in rows
    ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(card_pic, r): r for r in cards}
        for n, f in enumerate(concurrent.futures.as_completed(futures), 1):
            try:
                futures[f]["digest"] = f.result()
            except Exception:
                pass
            progress(f"{s['name']} • checking card {n} of {len(rows)}")
    return dict(info=s, cards=cards)


def normal(s):
    return "".join(x for x in s.casefold() if x.isalnum())


def supplement(lib, sets, artists, species):
    extra = defaultdict(list)
    oldnames = {normal(s["name"]) for s in sets.values() if s["language"] == "en"}
    artids = defaultdict(list)
    for id, a in artists.items():
        artids[normal(a["name"])].append(id)
    for package in lib.get("extras", {}).values():
        s = package["info"]
        if s.get("source") == "CardCorpus":
            add_corpus(package, sets, artists, species, extra)
            continue
        if normal(s["name"]) in oldnames:
            continue
        sid = "online/en/" + s["id"]
        date = s["releaseDate"].replace("/", "-")
        sets[sid] = dict(
            id=sid,
            name=s["name"],
            english_name=s["name"],
            language="en",
            era_name=s["series"],
            type="online",
            released=date,
            card_count=len(package["cards"]),
        )
        for i, r in enumerate(package["cards"]):
            c = sid + "/" + r["id"]
            artist = r["artist"]
            if artist:
                ids = artids[normal(artist)]
                a = (
                    ids[0]
                    if len(ids) == 1
                    else "online-" + hashlib.sha256(artist.encode()).hexdigest()[:16]
                )
                artists.setdefault(a, dict(id=a, name=artist))
                extra["card_artists"].append(dict(card_id=c, artist_id=a))
            for dex in r["nationalPokedexNumbers"] or []:
                if dex in species:
                    extra["card_species"].append(dict(card_id=c, dex=dex))
            image = None
            if r.get("digest") and re.fullmatch(r"[A-Za-z0-9.\-_]+", r["id"]):
                file = cache / ("card-" + r["id"] + ".jpg")
                if file.is_file():
                    image = c + "-ref"
                    lib["files"][image] = [str(file), 0, file.stat().st_size]
                    extra["images"].append(
                        dict(image_id=image, file=image, sha256=r["digest"])
                    )
            extra["cards"].append(
                dict(
                    id=c,
                    name=r["name"],
                    english_name=r["name"],
                    number=r["number"],
                    local_id=r["number"],
                    set_id=sid,
                    language="en",
                    rarity=r["rarity"],
                    card_type=(r["supertype"] or "").lower().replace("é", "e"),
                    painting_id=None,
                    released_sort=date + f" {i:05}",
                    credit=artist,
                    image_id=image,
                    image_variant=None,
                    image_exact=int(bool(image)),
                )
            )
    return extra


corpus = "https://raw.githubusercontent.com/cardcorpus/pokemon-card-dataset/main/v1/sets/"


def corpus_json(path):
    try:
        return json.loads(fetch(corpus + path))
    except OSError:
        api = "https://api.github.com/repos/cardcorpus/pokemon-card-dataset/contents/v1/sets/"
        return json.loads(fetch(api + path, "application/vnd.github.raw+json"))


def releases(sets):
    result = []
    today = time.strftime("%Y-%m-%d", time.gmtime())
    names = {(v["language"], normal(v["name"])) for v in sets.values()}
    for catalog, lang in [("english", "en"), ("japanese", "ja")]:
        for s in corpus_json(catalog + ".json")["sets"]:
            sid = s["id"]
            date = (s.get("released") or {}).get("date", "")
            if not date or date > today or s.get("type") in ("digital", "online", "pocket", "tcg_pocket"):
                continue
            if not re.fullmatch(catalog + r"/[A-Za-z0-9_.-]+", sid):
                continue
            prior = sets.get(sid)
            state = "Available"
            if prior:
                state = "In library" if prior.get("card_count") == s.get("cardCount") else "Count conflict"
            elif (lang, normal(s["name"])) in names:
                state = "Name conflict"
            result.append(dict(id=sid, name=s["name"], date=date, lang=lang,
                               count=s.get("cardCount"), type=s.get("type"), state=state))
    return sorted(result, key=lambda x:(x["date"], x["id"]), reverse=True)


def corpus_set(info, progress):
    sid = info["id"]
    check(re.fullmatch(r"(english|japanese)/[A-Za-z0-9_.-]+", sid), "Unexpected set ID")
    progress("Reading CardCorpus • " + info["name"])
    rows = corpus_json(sid + ".json")["cards"]
    check(rows and len(rows) == len({c["id"] for c in rows}) == info["count"]
          and all(c["set"] == sid for c in rows), "Inconsistent set. Recheck releases.")
    keep = "id name englishName number rarity cardType artists species painting variants credit".split()
    cards = [{k:c.get(k) for k in keep} for c in rows]
    for c in cards:
        c["variants"] = [{k:v.get(k) for k in ("id","name","role","finish","edition","stamp")}
                         for v in c["variants"] or []]
        check(len(c["variants"]) == len({v["id"] for v in c["variants"]}), "Duplicate printing")
    return dict(info=dict(info, source="CardCorpus"), cards=cards)


def add_corpus(package, sets, artists, species, extra):
    s = package["info"]
    sid = s["id"]
    if sid in sets:
        return
    sets[sid] = dict(id=sid, name=s["name"], english_name=s["name"], language=s["lang"],
                     era_name="CardCorpus draft", type=s.get("type"), released=s["date"],
                     draft=True, card_count=len(package["cards"]))
    for i, r in enumerate(package["cards"]):
        cid = sid + "/" + r["id"]
        for artist in r["artists"] or []:
            aid = artist["id"]
            artists.setdefault(aid, dict(id=aid, name=artist.get("name") or aid))
            extra["card_artists"].append(dict(card_id=cid, artist_id=aid))
        for sp in r["species"] or []:
            if int(sp["id"]) in species:
                extra["card_species"].append(dict(card_id=cid, dex=int(sp["id"])))
        extra["cards"].append(dict(id=cid, name=r["name"], english_name=r["englishName"] or r["name"],
            number=(r["number"] or {}).get("printed"), local_id=r["id"], set_id=sid,
            language=s["lang"], rarity=r["rarity"], card_type=r["cardType"],
            painting_id=(r["painting"] or {}).get("id"), released_sort=s["date"] + f" {i:05}",
            credit=r["credit"], image_id=None, image_variant=None, image_exact=0))
        for j, v in enumerate(r["variants"]):
            extra["variants"].append(dict(v, card_id=cid, image_exact=0, image_id=None, sort=j))
