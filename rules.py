from packs import *
import online as feeds
from collections import defaultdict, Counter

roles = "standard parallel print_run special error test oversized serial_code".split()
defaults = dict(
    lang="Both",
    scope="Printings",
    sort="Release",
    roles=roles[:4],
    world=False,
    cameos=True,
    splitLanguages=False,
    stand=True,
    paper="A4",
    gap=2,
    margin=5,
    pockets=9,
    reduce=False,
    cuts="Outline",
    style="Colour",
    quality="Fine",
    keep=False,
    additions=False,
    contents=["Cover", "Sheets", "Checklist", "Shopping", "Calibration"],
    filters={},
    plus=[],
    minus=[],
)


def key(*xs):
    return json.dumps(xs, ensure_ascii=False, separators=(",", ":"))


# TCGdex associates some alternate illustrations with the base collector
# number. Only relocate documented species, and only on these painting IDs.
# An unrelated painting, missing ID, or a corrected source is left alone.
CAMEO_MOVES = {
    "pokemon-communication-30in": ("pokemon-communication-xz5t", (1, 13, 25, 35, 100, 120, 132)),
    "choice-band-9oq0": ("choice-band-yakj", (57,)),
    "beast-ring-fk99": ("beast-ring-q9yq", (800, 794, 806)),
    "lillie-j0bn": ("lillie-gcnh", (35,)),
    "tate-liza-erfs": ("tate-liza-uq4i", (337,)),
    "professor-elm-s-lecture-6800": ("professor-elm-s-lecture-2g8t", (446, 172, 175)),
}


def split_languages(o):
    return o.get("splitLanguages", False) and o["lang"] == "Both"


def section(e, o):
    if e.get("via"):
        return "Cameos"
    if e.get("empty"):
        return "Reserved"
    if split_languages(o):
        return "English" if e["lang"] == "en" else "Japanese"
    return "Binder"


def hashof(x):
    return hashlib.sha256(
        json.dumps(x, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def form(name):
    for code in ["Alolan", "Galarian", "Hisuian", "Paldean", "Mega", "Primal"]:
        if re.match("^" + code + r"\s+\S", name):
            return code
    if re.search(r"\bVMAX$", name):
        return "VMAX"
    if re.fullmatch(r"Unown [A-Z!?]", name):
        return name
    return "Unclassified"


def seat(entries, prior):
    by = {e["slot"]: e for e in entries}
    out = []
    for k in prior:
        out.append(by.pop(k, dict(slot=k, empty=True)))
    return [
        dict(e, pos=i + 1, new=e["slot"] not in setprior)
        for setprior in [set(prior)]
        for i, e in enumerate(out + list(by.values()))
    ]


def difference(old, new):
    report = {}
    for name in ["cards", "variants", "images"]:
        x, y = getattr(old, name), getattr(new, name)
        report[name] = dict(
            added=sorted(y.keys() - x.keys()),
            removed=sorted(x.keys() - y.keys()),
            changed={
                k: {
                    a: [x[k].get(a), y[k].get(a)]
                    for a in x[k].keys() | y[k].keys()
                    if x[k].get(a) != y[k].get(a)
                }
                for k in sorted(x.keys() & y.keys())
                if x[k] != y[k]
            },
        )
    return report


class Library:
    def __init__(self, lib, corrections=None):
        self.corrections = corrections or {}
        self.lib = lib
        self.groups = defaultdict(dict)
        self.names = {}
        self.notes = {}
        with closing(db(lib)) as d:
            d.row_factory = sqlite3.Row
            tables = {
                r[0]
                for r in d.execute("select name from sqlite_master where type='table'")
            }

            extra = defaultdict(list)
            side = root / "artwork.sqlite"
            if side.is_file() and "arts" not in tables and not lib.get("starter"):
                try:
                    with closing(sqlite3.connect(side.as_uri()+"?mode=ro&immutable=1", uri=True)) as aux:
                        aux.row_factory = sqlite3.Row
                        aux.execute("pragma trusted_schema=off")
                        ids = {r[0] for r in aux.execute("select card from art_crops")}
                        if ids and ids.issubset({r[0] for r in d.execute("select id from cards")}):
                            side_rows = {t:[dict(r) for r in aux.execute("select * from "+t)]
                                         for t in ("art_scenes", "art_tags", "arts")}
                            extra.update(side_rows)
                except sqlite3.DatabaseError:
                    pass

            def rows(t):
                if t in tables:
                    for r in d.execute("select * from " + t):
                        row = dict(r)
                        optional = {
                            "cards": "image_id image_variant image_exact painting_id english_name number rarity card_type credit released_sort",
                            "variants": "image_id image_exact edition finish stamp",
                            "sets": "english_name era_name type released",
                            "species": "family_id evolves_from artwork",
                            "cameos": "via",
                        }
                        for field in optional.get(t, "").split():
                            row.setdefault(field, None)
                        yield row
                yield from extra[t]

            def index(t, k="id"):
                return {r[k]: r for r in rows(t)}

            self.species = sp = index("species", "dex")
            for dex, en, ja, family, parent in json.loads(Path(__file__).with_name("species.json").read_bytes()):
                sp.setdefault(dex, dict(dex=dex, name_en=en, name_ja=ja, family_id=family,
                                        evolves_from=parent, artwork=None))
            ar = index("artists")
            self.sets = index("sets")
            extra.update(feeds.supplement(lib, self.sets, ar, sp))
            self.cards = index("cards")
            self.images = index("images", "image_id")
            self.variants = {key(v["card_id"], v["id"]): v for v in rows("variants")}
            self.vocab = {(x["kind"], x["id"]): x["label"] for x in rows("vocab")}
            self.badsets = {
                x[0]
                for x in d.execute(
                    "select s.id from sets s left join cards c on c.set_id=s.id group by s.id having count(c.id)!=s.card_count"
                )
            }

            self.links = defaultdict(lambda: defaultdict(list))

            def add(kind, i, title, c, note="", order=0, via=""):
                k = kind + "/" + str(i)
                self.names[k] = title
                self.groups[k][c] = (order, via)
                self.notes[k] = note or ""

            self.portraits = {}
            self.dexlinks = defaultdict(list)
            for i, s in sp.items():
                k = "Pokémon/" + str(i)
                self.names[k] = f"{i:04}  {s['name_en']}  {s['name_ja']}"
                self.groups[k] = {}
                self.notes[k] = ""
                path = s.get("artwork")
                local = feeds.cache / f"dex-{i}.jpg"
                if path in lib["files"]:
                    self.portraits[i] = ("Pack", path)
                elif local.is_file():
                    self.portraits[i] = ("PokéAPI", str(local))
            for x in rows("card_species"):
                c = x["card_id"]
                i = x["dex"]
                s = sp[i]
                label = f"{i:04}  {s['name_en']}  {s['name_ja']}"
                self.dexlinks[c].append(i)
                self.links[c]["species"].append(s["name_en"])
                add("Pokémon", i, label, c)
                a = s
                seen = set()
                while a["evolves_from"] in sp and a["dex"] not in seen:
                    seen.add(a["dex"])
                    a = sp[a["evolves_from"]]
                add(
                    "Evolution",
                    s["family_id"] or i,
                    a["name_en"] + " line",
                    c,
                    order=len(seen),
                )
            for x in rows("card_artists"):
                c = x["card_id"]
                i = x["artist_id"]
                name = ar[i]["name"]
                self.links[c]["artist"].append(name)
                add("Artists", i, name, c)
            self.cameo_choices = {}
            self.cameo_sources = defaultdict(dict)
            self.cameo_removed = defaultdict(dict)
            by_art = defaultdict(list)
            targets = {art for art, _ in CAMEO_MOVES.values()}
            for cid, card in self.cards.items():
                if card["painting_id"] in targets:
                    by_art[card["painting_id"]].append(cid)
            for x in rows("cameos"):
                i, cid = x["dex"], x["card_id"]
                if cid not in self.cards or i not in sp or i in self.dexlinks[cid]:
                    continue
                source = x["via"] or "source unspecified"
                target, species = CAMEO_MOVES.get(self.cards[cid]["painting_id"], (None, ()))
                if i in species:
                    self.cameo_removed[i][cid] = source
                    for dest in by_art[target]:
                        if i not in self.dexlinks[dest]:
                            self.cameo_sources[i].setdefault(dest, "corrected art")
                    continue
                self.cameo_sources[i][cid] = source
            for i in self.cameo_sources.keys() | self.cameo_removed.keys():
                s = sp[i]
                group = f"Cameos/{i}"
                self.names[group] = s["name_en"] + "  " + s["name_ja"]
                self.notes[group] = "Community and same-painting links • artwork corrections • incomplete"
                self.groups[group] = {cid: (0, via) for cid, via in self.cameo_sources[i].items()}
            for x in rows("pieces"):
                add(
                    "Connecting",
                    x["group_key"],
                    x["format"] + " · " + x["group_key"],
                    x["card_id"],
                    "Printed pieces only. Other connecting artwork is not recorded.",
                    x["position"],
                )
            co = index("collections")
            for x in rows("collection_items"):
                i = x["collection_id"]
                if i in co:
                    add(
                        "Themes",
                        i,
                        co[i]["title"],
                        (x["card_id"], x.get("variant_id")),
                        co[i].get("coverage"),
                    )
            scenes = index("art_scenes", "tag")
            arts = index("arts")
            paint = defaultdict(list)
            for c, r in self.cards.items():
                if r["painting_id"]:
                    paint[r["painting_id"]].append(c)
                add("Sets", r["set_id"], self.sets[r["set_id"]]["name"], c)
                add("Custom", "all", "All cards", c)
            for x in rows("art_tags"):
                a = arts.get(x.get("art"))
                s = scenes.get(x.get("tag"))
                if a and s and x.get("sure") == 1:
                    for c in paint[a["key"]]:
                        add(
                            "Computed",
                            x["tag"],
                            "Computed theme · " + s["label"],
                            c,
                            "AI • sure only • recorded precision "
                            + str(s.get("precision")),
                        )
            if not scenes:
                legacy = index("tag_info", "tag")
                for x in rows("card_tags"):
                    tag = legacy.get(x.get("tag"))
                    if tag and x.get("card_id") in self.cards:
                        add("Computed", x["tag"], "Computed theme · " + tag["label"],
                            x["card_id"], "Legacy AI tags • no sure flag • precision " +
                            str(tag.get("precision") or "unreported"))
            dist = index("distributions")
            ds = defaultdict(list)
            for x in rows("variant_distributions"):
                z = dist.get(x["distribution_id"], {})
                ds[key(x["card_id"], x["variant_id"])].extend(
                    [z.get("name"), z.get("category")]
                )
            self.entries = defaultdict(list)
            self.coverage = []
            self.options = defaultdict(set)
            for k, v in self.variants.items():
                self.entries[v["card_id"]].append(v)
            for c, r in self.cards.items():
                self.entries[c] = [
                    self.entry(c, r, v, ds) for v in self.entries[c] or [{}]
                ]

    def portrait(self, i):
        src, name = self.portraits[i]
        if src == "Pack":
            path, offset, size = self.lib["files"][name]
            check(size <= 20000000, "Oversized artwork")
            with open(path, "rb") as f:
                f.seek(offset)
                return feeds.decode(f.read(size))
        return feeds.decode(Path(name).read_bytes())

    def entry(self, c, r, v, ds):
        s = self.sets[r["set_id"]]
        vid = v.get("id")
        k = key(c, vid)
        issues = []
        labels = []
        for field in ["edition", "finish", "stamp", "role"]:
            code = v.get(field)
            if not code:
                continue
            if (field == "role" and code not in roles) or (
                (field, code) not in self.vocab and field != "role"
            ):
                issues.append("Unknown " + field + " " + code)
            if field != "role" or code not in roles[:4]:
                labels.append(self.vocab.get((field, code), code.replace("_", " ")))
        if v and not v.get("role"):
            issues.append("Unknown role (not stated)")
        if not v:
            issues.append("Printing not specified")
        if s["id"] in self.badsets:
            issues.append("Set count mismatch")
        if r.get("image_exact") and not self.images.get(r.get("image_id")):
            issues.append("Contradiction in card picture")
        if v and v.get("image_exact") and not self.images.get(v.get("image_id")):
            issues.append("Contradiction in exact picture")
        if (
            v
            and v.get("image_exact")
            and r["image_exact"]
            and r["image_variant"] == vid
            and v["image_id"] != r["image_id"]
        ):
            issues.append("Contradiction in card reference")
        if not self.links[c]["artist"]:
            issues.append("No artist")
        if not self.links[c]["species"]:
            issues.append("No species")
        if not r["painting_id"]:
            issues.append("No painting")

        def pic(x):
            im = self.images.get(x.get("image_id"))
            if im and x.get("image_exact") == 1 and im["file"] in self.lib["files"]:
                return im

        im = pic(v)
        mode = "Exact"
        caption = ""
        if not im:
            im = pic(r)
            other = self.variants.get(key(c, r["image_variant"]), {})
            mode = "Stand-in" if im else "None"
            caption = (
                "Shows " + (other.get("name") or r["image_variant"] or "card reference")
                if im
                else "No exact picture in this library"
            )
            if im and other.get("finish") and "holo" not in caption.lower():
                caption += " " + self.vocab.get(
                    ("finish", other["finish"]), other["finish"].replace("_", " ")
                )
            issues.append(mode if im else caption)
        if s.get("draft"):
            issues.append("CardCorpus draft")
        if c.startswith("online/en/"):
            issues.append("Online addition • Pokémon TCG data")
            if im:
                caption = "Set image • printing unspecified"
        for issue in issues:
            self.coverage.append([issue, c, vid, r["name"], s["name"]])
        filters = dict(
            form=self.corrections.get(c, form(r["english_name"] or r["name"])),
            set=s["name"],
            era=s["era_name"],
            date=s["released"],
            rarity=r["rarity"],
            card_type=r["card_type"],
            promo="Promo" if s["type"] == "promo" else "Other",
            distribution=ds[k],
            **{f: v.get(f) for f in ["finish", "edition", "stamp", "role"]},
            **self.links[c],
        )
        for f, z in filters.items():
            self.options[f].update(
                str(a) for a in (z if isinstance(z, list) else [z]) if a
            )
        return dict(
            id=k,
            card=c,
            variant=vid,
            name=r["name"],
            english=r["english_name"],
            number=r["number"] or r["local_id"],
            lang=r["language"],
            set=s["name"],
            sid=s["id"],
            artist=", ".join(self.links[c]["artist"]) or r["credit"] or "Uncredited",
            printing=" · ".join(
                dict.fromkeys([v.get("name") or "Printing not specified", *labels])
            ),
            painting=r["painting_id"],
            role=v.get("role"),
            world=(s["english_name"] or "").startswith("World Championships"),
            mode=mode,
            caption=caption,
            image=im and im["file"],
            sha=im and im["sha256"],
            issues=issues,
            filters=filters,
            date=r["released_sort"],
            order=v.get("sort", 0),
        )

    def apply_cameos(self, choices):
        self.cameo_choices = choices
        for i in self.cameo_sources.keys() | self.cameo_removed.keys():
            overrides = choices.get(str(i), {})
            self.groups[f"Cameos/{i}"] = {
                cid: (0, source if cid in self.cameo_sources[i] else "manual")
                for cid, source in {**self.cameo_removed[i], **self.cameo_sources[i]}.items()
                if overrides.get(cid, cid in self.cameo_sources[i])
            }

    def select(self, g, o, owned, prior=()):
        group = self.groups[g]
        cameo = False
        if o.get("cameos") and g.startswith("Pokémon/"):
            guest = self.groups.get("Cameos/" + g.split("/")[1], {})
            group = {
                **group,
                **{c: (1, v) for c, (_, v) in guest.items() if c not in group},
            }
        counts = Counter()
        items = []
        alerts = set()
        seen = set()
        included = set(o["plus"])
        removed = set(o["minus"])
        for ref, (order, via) in group.items():
            c, only = ref if isinstance(ref, tuple) else (ref, None)
            for e in self.entries[c]:
                if (only and only != e["variant"]) or e["id"] in seen:
                    continue
                seen.add(e["id"])
                if o["lang"] not in ("Both", e["lang"]):
                    continue
                if e["id"] in removed:
                    continue
                if e["id"] not in included:
                    if any(
                        a and a not in (z if isinstance(z, list) else [str(z)])
                        for f, a in o["filters"].items()
                        for z in [e["filters"].get(f)]
                    ):
                        continue
                    if e["world"] and not o["world"]:
                        counts["World"] += 1
                        continue
                    if e["role"] in roles and e["role"] not in o["roles"]:
                        counts[e["role"]] += 1
                        continue
                alerts.update(
                    x
                    for x in e["issues"]
                    if x.startswith(
                        ("Unknown", "Set count", "Printing", "Contradiction", "CardCorpus draft")
                    )
                )
                if via:
                    cameo = True
                    alerts.add("Cameos • incomplete evidence")
                if c.startswith("online/en/"):
                    alerts.add("Online addition • Pokémon TCG data")
                x = dict(e, slot=e["id"], owned=e["id"] in owned, via=via, rank=order)
                if not o["stand"] and x["mode"] == "Stand-in":
                    x.update(
                        mode="None",
                        image=None,
                        caption="No exact picture in this library",
                    )
                items.append(x)

        def sort(x):
            n = re.match(r"\d+", x["number"])
            if split_languages(o):
                return (bool(x["via"]), x["lang"] != "en", x["date"] or "",
                        x["sid"], x["card"], x["order"], x["id"])
            a = {
                "Release": x["date"] or "",
                "Set": x["set"],
                "Number": int(n[0]) if n else 999999,
                "Rarity": x["filters"]["rarity"] or "",
            }[o["sort"]]
            return x["rank"], a, x["sid"], x["card"], x["order"], x["id"]

        items.sort(key=sort)
        total = len(items)
        if o["scope"] == "Artwork":
            bins = defaultdict(list)
            for x in items:
                bins[
                    (
                        key("art", x["painting"])
                        if x["painting"]
                        else key("card", x["card"])
                    )
                ].append(x)
            items = []
            for k, vals in bins.items():
                x = min(
                    vals, key=lambda a: (bool(a["via"]), ["Exact", "Stand-in", "None"].index(a["mode"]))
                )
                items.append(
                    dict(
                        x,
                        slot=k,
                        owned=any(a["owned"] for a in vals),
                        others=[a["id"] for a in vals if a != x],
                    )
                )
            items.sort(key=sort)
        if o["filters"].get("form"):
            alerts.add("Form grouping derived from card names")
        if g.startswith(("Computed/", "Cameos/")):
            alerts.add("Computed or incomplete evidence")
        if o["minus"] or o["plus"]:
            alerts.add("Manual edits")
        if self.lib["test"] or self.lib["fixture"]:
            alerts.add("Test data")
        if self.lib.get("excluded"):
            alerts.add("Unreadable packs excluded")
        if self.lib["missing"]:
            alerts.add("Missing files")
        if o["additions"]:
            alerts.add("Additions only")
        if o["keep"] and o["scope"] == "Artwork":
            # Preserve 0.9 cameo slots when a painting has no direct slot.
            direct = set(prior)
            prior = [key("art", json.loads(k)[1]) if k.startswith('["cameo-art",')
                     and key("art", json.loads(k)[1]) not in direct else k for k in prior]
        placed = seat(items, prior if o["keep"] else [])
        if o["keep"]:
            # Display sections independently from the stored pocket sequence.
            if split_languages(o):
                placed.sort(key=lambda e: (bool(e.get("via")), bool(e.get("empty")),
                                           sort(e) if not e.get("empty") else ()))
        if (
            sum(1 + len(x.get("others", [])) for x in placed if not x.get("empty"))
            != total
        ):
            alerts.add("Count mismatch")
        rule = (
            (
                "Form grouping derived from card names • "
                if o["filters"].get("form")
                else ""
            )
            + ("Own + separate cameos / " if cameo else "")
            + o["scope"]
            + " / "
            + ("English then Japanese by date" if split_languages(o) else o["lang"])
            + " / "
            + ", ".join(o["roles"])
            + (" + World Championships" if o["world"] else " • no World Championships")
            + " "
            + ", ".join(f + "=" + v for f, v in o["filters"].items() if v)
        )
        return dict(
            title=self.names[g],
            rule=rule,
            note=(
                "Cameos last • community, shared artwork or corrected links • incomplete"
                if cameo
                else self.notes[g]
            ),
            cameos=sum(bool(x["via"]) for x in items),
            excluded={k: counts[k] for k in roles + ["World"] if k not in o["roles"]},
            entries=placed,
            printings=total,
            issues=sorted(alerts),
            pictures=dict(Counter(x["mode"] for x in items)),
            languages=dict(Counter(x["lang"] for x in items)),
        )
