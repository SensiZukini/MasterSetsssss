from printing import *
import threading, time, webbrowser, subprocess, secrets, base64, traceback, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
from uuid import uuid4
import zipfile

exports = root / "Exports"
exports.mkdir(exist_ok=True)
asset = Path(__file__).resolve().parent
lock = threading.RLock()
drawing = threading.Lock()
token = secrets.token_urlsafe(24)
active = get("active")
lib = None
prefs = get(
    "prefs",
    dict(
        globalOptions=defaults,
        options={},
        owned=[],
        positions={},
        custom={},
        history={},
    ),
)
prefs.setdefault("corrections", {})
prefs.setdefault("reviews", {})
prefs.setdefault("cameoChoices", {})
prefs["globalOptions"].setdefault("cameos", True)
for group_options in prefs["options"].values():
    group_options.setdefault("cameos", True)
lib = Library(active, prefs["corrections"]) if active else None
if lib:
    lib.apply_cameos(prefs["cameoChoices"])
jobs = get("jobs", [])
paused = get("paused", False)
for j in jobs:
    if j["state"] == "running":
        j["state"] = "pending"
message = ""
retry_scan = None
busy = False
plan = None


def save():
    with closing(state()) as d, d:
        d.executemany("replace into kv values(?,?)",
                      [("prefs", json.dumps(prefs, ensure_ascii=False)),
                       ("jobs", json.dumps(jobs, ensure_ascii=False))])


def customs():
    if lib:
        for k, v in prefs["custom"].items():
            lib.names[k] = v
            lib.groups[k] = lib.groups["Custom/all"]
            lib.notes[k] = "Saved selection"


customs()


def opts(g):
    return prefs["options"].get(g, prefs["globalOptions"])


def position_key(g, scope, separate=None):
    return key(g, scope, separate) if separate else key(g, scope)


def choose(g, o, L=None, separate=None):
    L = L or lib
    if o["lang"] == "All":
        combined, fp, pk = choose(g, dict(o, lang="Both"), L)
        combined["singleLanguages"] = {}
        hashes = [fp]
        for lang in ("en", "ja"):
            selected, digest, _ = choose(g, dict(o, lang=lang), L, lang)
            selected.pop("portrait", None)
            combined["singleLanguages"][lang] = selected
            combined["issues"] = list(dict.fromkeys(combined["issues"] + selected["issues"]))
            hashes.append(digest)
        return combined, hashof(hashes), pk
    if o["scope"] == "Both":
        master, first, pk = choose(g, dict(o, scope="Printings"), L, separate)
        art, second, _ = choose(g, dict(o, scope="Artwork"), L, separate)
        art.pop("portrait", None)
        master["artwork"] = art
        master["issues"] = list(dict.fromkeys(master["issues"] + art["issues"]))
        return master, hashof([first, second]), pk
    pk = position_key(g, o["scope"], separate)
    prior = prefs["positions"].get(pk, {})
    if o["keep"] and prior:
        check(
            prior["pockets"] == o["pockets"],
            "Use the original binder size to keep positions",
        )
    check(not o["additions"] or o["keep"], "Choose Keep positions for additions")
    data = L.select(g, o, set(prefs["owned"]), prior.get("slots", []))
    # Acknowledgements apply only to the same snapshot and identical findings.
    findings = [x for x in data["issues"] if x.startswith(("Unknown ", "Contradiction"))]
    if findings:
        review = hashof([L.lib["catalog_sha256"], g, findings,
                         [(e["id"],e["issues"]) for e in data["entries"]
                          if not e.get("empty") and any(x in findings for x in e["issues"])]])
        data["review"] = review
        data["findings"] = findings
        if prefs["reviews"].get(g) == review:
            data["issues"] = [x for x in data["issues"] if x not in findings]
            data["reviewed"] = True
    if (
        data["entries"]
        and g.startswith(("Pokémon/", "Cameos/"))
        and o["style"] != "Text"
        and "Cover" in o["contents"]
    ):
        i = int(g.split("/")[1])
        if i in L.portraits:
            try:
                data["portrait"] = base64.b64encode(L.portrait(i)).decode()
                data["portraitSource"] = L.portraits[i][0]
            except Exception:
                data["issues"].append("Unreadable portrait")
    fp = (
        hashof(
            [
                TEMPLATE,
                dict(
                    data,
                    entries=[
                        {k: v for k, v in e.items() if k != "new"}
                        for e in data["entries"]
                    ],
                ),
                o,
                bool(L.lib["missing"]),
            ]
        )
        if not o["additions"]
        else hashof([data, o, TEMPLATE])
    )
    return data, hashof([fp, "greyscale-v2"]) if o["style"] == "Grey" else fp, pk


def valid(item, fp):
    try:
        if item["fp"] != fp:
            return False
        directory = exports / item["path"]
        manifest = directory / "manifest.json"
        if (
            not manifest.is_file()
            or hashof(manifest.read_text("utf8")) != item["manifest"]
        ):
            return False
        for name, digest in json.loads(manifest.read_text("utf8"))["outputs"].items():
            with open(directory / name, "rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    return False
        return True
    except Exception:
        return False


def launch(fn):
    global busy, message
    check(
        not busy and not any(j["state"] == "running" for j in jobs),
        "Wait for the running job or cancel the queue first",
    )
    busy = True
    message = "Preparing…"

    def work():
        global busy, message
        try:
            message = fn()
        except Exception as e:
            message = str(e)
            traceback.print_exc()
        finally:
            busy = False

    threading.Thread(target=work, daemon=True).start()


def progress(s):
    global message
    message = s


def install(folder, test, exclude=None):
    global retry_scan
    retry_scan = None
    try:
        new = scan(folder, test, progress, exclude)
    except PackProblems as error:
        if error.can_retry:
            retry_scan = (folder, test, error.problems)
        raise
    new["extras"] = (
        active.get("extras", {}) if active and test == active["test"] else {}
    )
    return activate(new)


def check_releases():
    progress("Checking English and Japanese releases…")
    rows = feeds.releases(lib.sets)
    put("releases", dict(date=time.strftime("%Y-%m-%d %H:%M"), rows=rows))
    return f"CardCorpus • {sum(r['state']=='Available' for r in rows)} unlisted sets. Review before adding."


def download_sets(ids):
    rows = get("releases", {}).get("rows", [])
    new = dict(active, extras=dict(active.get("extras", {})), files=dict(active["files"]))
    added = []
    names = {(v["language"], feeds.normal(v["name"])) for v in lib.sets.values()}
    for info in rows:
        sid = info["id"]
        name = (info["lang"], feeds.normal(info["name"]))
        if sid not in ids or sid in lib.sets or name in names or info["state"] != "Available":
            continue
        new["extras"][sid] = feeds.corpus_set(info, progress)
        added.append(sid)
        names.add(name)
    check(added, "No new sets selected. Check releases again.")
    activate(new)
    return f"Added {len(added)} CardCorpus drafts • see Changes.json"


def refresh_set(clear=False):
    new = dict(
        active,
        files={
            k: v for k, v in active["files"].items() if not k.startswith("online/en/")
        },
        extras=dict(active.get("extras", {})),
    )
    if clear:
        new["extras"] = {}
        activate(new)
        return "Online additions hidden. Your pack records are active."
    latest = feeds.catalog_sets()[0]
    if any(
        not key.startswith("online/")
        and r["language"] == "en"
        and feeds.normal(r["name"]) == feeds.normal(latest["name"])
        for key, r in lib.sets.items()
    ):
        return latest["name"] + " is already in the pack catalog."
    check(
        not any(j["state"] in ["running", "pending"] for j in jobs),
        "Finish or cancel pending exports before adding a set",
    )
    package = feeds.latest(progress, latest)
    new["extras"][latest["id"]] = package
    activate(new)
    rows = package["cards"]
    return f"{latest['name']} • {len(rows)} draft cards, {sum('digest' in r for r in rows)} set images. Review Changes.json."


def fill_art():
    ids = list(lib.species)
    missing = []
    for i in ids:
        try:
            if i not in lib.portraits:
                raise ValueError()
            lib.portrait(i)
        except Exception:
            missing.append(i)
    errors = feeds.fill(missing, progress)
    for i in missing:
        if i not in errors:
            lib.portraits[i] = ("PokéAPI", str(feeds.cache / f"dex-{i}.jpg"))
        else:
            lib.portraits.pop(i, None)
    return f"{len(ids)-len(errors)} of {len(ids)} species portraits decoded. {len(errors)} missing. See Portrait-errors.json."


def activate(new):
    global lib, active, plan
    candidate = Library(new, prefs["corrections"])
    candidate.apply_cameos(prefs["cameoChoices"])
    report = {"affected": {}, "snapshot": new["created"]}
    if lib:
        progress("Comparing snapshots…")
        report.update(difference(lib, candidate))
        report["pictureChanges"] = {}
        for table in ["cards", "variants"]:
            oldrows = getattr(lib, table)
            newrows = getattr(candidate, table)
            for k in oldrows.keys() | newrows.keys():

                def sig(L, r):
                    m = L.images.get(r.get("image_id"))
                    return m and m["sha256"] if r.get("image_exact") else None

                before = sig(lib, oldrows.get(k, {}))
                after = sig(candidate, newrows.get(k, {}))
                if before != after:
                    report["pictureChanges"][k] = [
                        (
                            "replaced"
                            if before and after
                            else "lost" if before else "added"
                        ),
                        before,
                        after,
                    ]
        added = defaultdict(list)

        def identity(row):
            return (row["set_id"], row["local_id"], row["name"])

        for k in report["cards"]["added"]:
            added[identity(candidate.cards[k])].append(k)
        report["possibleRenames"] = {
            k: added[identity(lib.cards[k])]
            for k in report["cards"]["removed"]
            if identity(lib.cards[k]) in added
        }
        for g, item in prefs["history"].items():
            if g in prefs["custom"]:
                candidate.groups[g] = candidate.groups["Custom/all"]
                candidate.names[g] = prefs["custom"][g]
                candidate.notes[g] = "Saved selection"
            if g not in candidate.names:
                report["affected"][g] = "No remaining membership"
                continue
            o = opts(g)
            cur, fp, _ = choose(g, o, candidate)
            if item["fp"] != fp:
                old = choose(g, o)[0] if g in lib.names else {}
                report["affected"][g] = (
                    ", ".join(k for k in cur if cur[k] != old.get(k))
                    or "Settings or ownership changed"
                )
        (root / "Changes.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), "utf8"
        )
    with closing(state()) as d, d:
        d.executemany("replace into kv values(?,?)",
                      [(k, json.dumps(v, ensure_ascii=False)) for k,v in
                       (("report", report), ("active", new))])
    active = new
    lib = candidate
    customs()
    plan = None
    return (
        "Checked "
        + str(len(new["files"]))
        + " files • "
        + str(len(new["missing"]))
        + " missing"
        + (f" • DRAFT · {len(new['excluded'])} unreadable files excluded" if new.get("excluded") else "")
        + (f" • {len(new['metadata_files'])} Mac metadata files ignored" if new.get("metadata_files") else "")
    )


def estimate(keys, o, force, kind=None):
    global plan
    todo = []
    pages = 0
    sizes = []
    members = []
    plan = None
    online(active)
    for i, g in enumerate(keys):
        if i % 20 == 0:
            progress(f"Planning {i} / {len(keys)}")
        if g not in lib.names:
            continue
        settings = o or opts(g)
        data, fp, _ = choose(g, settings)
        if data["entries"]:
            members.append([g, fp])
        if not data["entries"] or (
            not force and valid(prefs["history"].get(g, {}), fp)
        ):
            continue
        n = sum(1 for _ in export_pages(data, settings))
        if not n:
            continue
        pages += n
        todo.append((g, settings))
        if len(sizes) < 3:
            with tempfile.TemporaryDirectory(dir=root) as td, drawing:
                build(Path(td), active, data, settings, fp)
                sizes.append((sum(p.stat().st_size for p in Path(td).iterdir()), n))
    plan = dict(
        items=todo,
        kind=kind,
        members=members,
        pages=pages,
        mb=round(
            sum(x for x, n in sizes) * pages / max(1, sum(n for x, n in sizes)) / 1e6, 2
        ),
        free=round(shutil.disk_usage(root).free / 1e6),
        samples=len(sizes),
    )
    return "Estimate ready"


def bundle():
    batch = get("bundle")
    check(batch, "Estimate a Pokémon or illustrator batch first.")
    check(
        not any(j["state"] in ["running", "pending"] for j in jobs),
        "Wait until exports finish.",
    )
    paths = []
    for g, fp in batch["members"]:
        item = prefs["history"].get(g, {})
        check(
            valid(item, fp),
            "Missing or changed output for " + g + ". Retry the batch first.",
        )
        directory = exports / item["path"]
        paths.extend(
            [
                p
                for p in directory.iterdir()
                if p.suffix == ".pdf" and not p.is_symlink()
            ]
        )
    check(paths, "There are no exported PDFs")
    check(
        sum(p.stat().st_size for p in paths) + 10000000
        < shutil.disk_usage(exports).free,
        "Not enough space for an extra ZIP copy",
    )
    target = exports / (batch["kind"] + "-" + uuid4().hex[:8] + ".zip")
    tmp = target.with_suffix(".partial")
    try:
        with zipfile.ZipFile(tmp, "w", allowZip64=True) as z:
            for i, p in enumerate(paths):
                if i % 20 == 0:
                    progress(f"Packing PDF {i+1} of {len(paths)}")
                z.write(p, p.relative_to(exports))
        tmp.rename(target)
    finally:
        tmp.unlink(missing_ok=True)
    return f"Saved {target.name} in Exports • {len(paths)} PDFs"


def worker():
    global paused
    while True:
        time.sleep(0.01 if any(x["state"] == "pending" for x in jobs) else 0.25)
        with lock:
            if paused or busy or not lib:
                continue
            j = next((x for x in jobs if x["state"] == "pending"), None)
            if not j:
                continue
            j.update(state="running", page=0)
            # Pending jobs are durable and replayed after interruption.
        temp = exports / (".partial-" + j["id"])
        start = time.time()
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        try:
            check(
                j["snapshot"] == active["catalog_sha256"],
                "Snapshot changed. Plan again.",
            )
            if temp.exists():
                shutil.rmtree(temp)
            g = j["g"]
            o = j["o"]
            data, fp, _ = choose(g, o)
            j["pages"] = sum(1 for _ in export_pages(data, o))

            def tick():
                while paused and j["state"] == "running":
                    time.sleep(0.2)
                if j["state"] == "cancelled":
                    raise InterruptedError()
                j["page"] += 1

            with drawing:
                meta = build(temp, active, data, o, fp, tick)
            with lock:
                if j["state"] == "cancelled":
                    raise InterruptedError()
                name = (
                    "Folio-"
                    + re.sub(r"[^\w-]+", "-", data["title"])[:46]
                    + "-"
                    + uuid4().hex[:10]
                )
                temp.rename(exports / name)
                for language, group, options in language_selections(data, o):
                    separate = options["lang"] if language and options["lang"] != "Both" else None
                    for scope, selected in scope_selections(group, options):
                        prefs["positions"][position_key(g, scope, separate)] = dict(
                            pockets=o["pockets"], slots=[e["slot"] for e in sorted(selected["entries"], key=lambda e:e["pos"])]
                        )
                prefs["options"][g] = o
                prefs["history"][g] = dict(
                    fp=fp,
                    path=name,
                    manifest=hashof(
                        (exports / name / "manifest.json").read_text("utf8")
                    ),
                )
                j.update(
                    state="done",
                    path=name,
                    seconds=round(time.time() - start, 2),
                    result=meta["status"],
                    low=len(meta["low_resolution"]),
                )
        except InterruptedError:
            pass
        except Exception as e:
            traceback.print_exc()
            j.update(state="failed", error=str(e))
            if getattr(e, "errno", 0) == 28 or getattr(e, "winerror", 0) == 112:
                paused = True
        finally:
            if os.name == "nt":
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
            if temp.exists():
                shutil.rmtree(temp, ignore_errors=True)
            with lock:
                save()
            import gc

            gc.collect(1)


def export_folder(job_id=None):
    """Resolve only local Folio packages, including after queue history is cleared."""
    exports.mkdir(exist_ok=True)
    if job_id is not None:
        job = next((j for j in jobs if j["id"] == job_id and j["state"] == "done"), None)
        check(job and job.get("path"), "This export is no longer in the queue history.")
        folder = (exports / job["path"]).resolve()
        check(folder.parent == exports and folder.is_dir(),
              "That package was moved or deleted. Try All exports or export it again.")
        return folder

    # Look at disk on demand. A previous export may have been moved or removed.
    options = []
    for folder in exports.glob("Folio-*"):
        try:
            if folder.resolve().parent != exports or not folder.is_dir():
                continue
            files = [f for f in folder.glob("*.pdf") if f.is_file()]
            if files:
                sheets = any(f.name.startswith(("Sheets-", "Ink saver-")) for f in files)
                options.append((sheets, max(f.stat().st_mtime_ns for f in files), folder))
        except OSError:
            continue
    return max(options)[2] if options else exports


def showfolder(p):
    check(p.is_dir(), "This folder is unavailable. Check the drive and try again.")
    if os.name == "nt":
        subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "explorer.exe"), str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


def action(a, b):
    global plan, paused, prefs, lib
    g = b.get("g", "")
    o = b.get("o")
    if a in ("scan", "draftScan", "art", "recheck", "clear", "latest", "releases", "download"):
        check(
            not any(j["state"] in ["running", "pending"] for j in jobs),
            "Finish or cancel queued exports before updating",
        )
    if a == "status":
        visible = [j for j in jobs if j["state"] == "running"] + [j for j in reversed(jobs) if j["state"] != "running"][:249]
        brief = [{k: v for k, v in j.items() if k != "o"} for j in reversed(visible)]
        times = [j["seconds"] for j in jobs if j.get("seconds")]
        return dict(
            jobs=brief,
            eta=round(sum(times[-100:])/min(100,len(times))*sum(j["state"]=="pending" for j in jobs)) if len(times)>=3 else None,
            counts=Counter(j["state"] for j in jobs),
            paused=paused,
            message=message,
            canRetry=bool(retry_scan and not busy and message.startswith("Folder check stopped.")),
            busy=busy,
            plan=plan
            and dict(plan, items=len(plan["items"]), members=len(plan["members"])),
            bundle=get("bundleName"),
            snapshot=active and active["catalog_sha256"],
        )
    if a == "browse":
        if os.name == "nt":
            return (
                subprocess.check_output(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-STA",
                        "-Command",
                        'Add-Type -AssemblyName System.Windows.Forms; $d=New-Object System.Windows.Forms.FolderBrowserDialog; if($d.ShowDialog() -eq "OK"){[Console]::OutputEncoding=[Text.Encoding]::UTF8; Write-Output $d.SelectedPath}',
                    ]
                )
                .decode("utf-8-sig")
                .strip()
            )
        from tkinter import Tk, filedialog

        r = Tk()
        r.withdraw()
        s = filedialog.askdirectory()
        r.destroy()
        return s
    if a == "starter":
        check(not active, "Import a folder to update an existing library")
        launch(lambda: activate(starter()))
        return
    if a == "bundle":
        launch(bundle)
        return
    if a == "releases":
        launch(check_releases)
        return
    if a == "download":
        launch(lambda: download_sets(b["ids"]))
        return
    if a == "art":
        launch(fill_art)
        return
    if a in ("latest", "clear"):
        check(
            not any(j["state"] in ["pending", "running"] for j in jobs),
            "Wait for any active exports",
        )
        launch(lambda: refresh_set(a == "clear"))
        return
    if a == "recheck":
        check(
            not active.get("starter"), "Choose Import to select your first pack folder"
        )
        launch(
            lambda: install(
                active.get("folder", str(Path(active["path"]).parent)), active["test"]
            )
        )
        return
    if a == "inspect":
        check(
            not active.get("starter"),
            "Import a pack folder to create its inspection report",
        )
        online(active)
        from inspection import report

        launch(lambda: report(active, progress))
        return
    if a == "quit":
        save()
        threading.Timer(0.4, server.shutdown).start()
        return
    if a == "draftScan":
        retry = retry_scan
        check(retry is not None, "Verify the folder first.")
        launch(lambda: install(*retry))
        return
    if a == "scan":
        launch(lambda: install(b["folder"], b["test"]))
        return
    if a == "info":
        rep = get("report", {})
        return dict(
            root=str(root),
            releases=get("releases", {}),
            setIDs=list(lib.sets) if lib else [],
            portraitGaps=[lib.names["Pokémon/"+str(i)] for i in lib.species if i not in lib.portraits] if lib else [],
            library=active
            and {
                k: v
                for k, v in active.items()
                if k not in ("files", "sources", "extras")
            },
            names=lib and lib.names,
            totalCards=len(lib.cards) if lib else 0,
            counts=lib and {k: len(v) for k, v in lib.groups.items()},
            portraits=lib and list(lib.portraits),
            species=lib and len(lib.species),
            supplements=active
            and [e["info"]["name"] for e in active.get("extras", {}).values()],
            options=lib and {k: sorted(v) for k, v in lib.options.items()},
            settings=prefs["globalOptions"],
            roles=roles,
            coverage=len(lib.coverage) if lib else 0,
            affected=rep.get("affected", {}),
            changes={
                k: {f: len(x) for f, x in v.items()}
                for k, v in rep.items()
                if k in ("cards", "variants", "images")
            },
        )
    if a in ("cameoList", "cameoSet"):
        check(g in lib.names and g.startswith(("Pokémon/", "Cameos/")), "Choose a Pokémon")
        dex = g.split("/")[1]
        i = int(dex)
        candidates = {**lib.cameo_removed.get(i, {}), **lib.cameo_sources.get(i, {})}
        defaults_for_species = lib.cameo_sources.get(i, {})
        if a == "cameoSet":
            check(not busy and not any(j["state"] in ("running", "pending") for j in jobs),
                  "Finish or cancel the export before changing cameos.")
            overrides = dict(prefs["cameoChoices"].get(dex, {}))
            if b.get("reset"):
                overrides.clear()
            for cid, value in b.get("choices", {}).items():
                check(cid in candidates and type(value) is bool, "Invalid cameo choice")
                if value == (cid in defaults_for_species):
                    overrides.pop(cid, None)
                else:
                    overrides[cid] = value
            if overrides:
                prefs["cameoChoices"][dex] = overrides
            else:
                prefs["cameoChoices"].pop(dex, None)
            lib.apply_cameos(prefs["cameoChoices"])
            plan = None
            save()
        rows = []
        for cid, via in candidates.items():
            e = next((x for x in lib.entries[cid] if x["image"]), lib.entries[cid][0])
            rows.append(dict(card=cid, via=via, default=cid in defaults_for_species,
                             enabled=cid in lib.groups.get("Cameos/"+dex, {}),
                             title=e["name"], english=e["english"], number=e["number"],
                             lang=e["lang"], set=e["set"], date=(e["date"] or "")[:10],
                             image=e["id"] if e["image"] else None,
                             caption=e["caption"] or "Card reference"))
        return sorted(rows, key=lambda x:(not x["default"], x["lang"], x["date"], x["card"]))
    if a == "options":
        return opts(g)
    if a == "view":
        online(active)
        data, fp, _ = choose(g, o)
        parts = list(export_pages(data, o))
        index = min(b["page"], len(parts) - 1)
        label = ""
        if parts:
            label, data, o, part = parts[index]
        data.pop("artwork", None)
        data.pop("singleLanguages", None)
        preview = ""
        if parts and not busy and not any(j["state"] == "running" for j in jobs):
            import pypdfium2 as pdfium

            with drawing, tempfile.TemporaryDirectory(dir=root) as td:
                path = Path(td) / "preview.pdf"
                pdf(path, active, data, o, [part], preview=True)
                doc = pdfium.PdfDocument(path)
                im = doc[0].render(scale=1.45).to_pil()
                out = io.BytesIO()
                im.save(out, "PNG")
                doc.close()
                preview = base64.b64encode(out.getvalue()).decode()
        entries = data.pop("entries")
        if o["keep"] and not split_languages(o):
            entries.sort(key=lambda e: bool(e.get("via")))
        return dict(
            data,
            edition=label, pages=len(parts),
            sections={name: next((i for i, (_, _, _, (_, rows)) in enumerate(parts)
                                  if parts[i][2]["lang"] == o["lang"] and parts[i][2]["scope"] == o["scope"] and rows and section(rows[0], o) == name), None)
                      for name in dict.fromkeys(section(e, o) for e in entries)},
            page=index,
            preview=preview,
            entries=entries[b["offset"] : b["offset"] + 50],
            total=len(entries),
            owned=sum(e.get("owned", False) for e in entries),
            grid=grid(o),
        )
    if a == "pick":
        query = b["query"].casefold()
        result = []
        for c, rows in lib.entries.items():
            for e in rows:
                if (
                    query
                    in (
                        e["name"]
                        + " "
                        + str(e["english"])
                        + " "
                        + e["set"]
                        + " "
                        + e["id"]
                    ).casefold()
                ):
                    result.append(
                        [
                            e["id"],
                            e["name"]
                            + " • "
                            + e["set"]
                            + " "
                            + e["number"]
                            + " • "
                            + e["printing"],
                        ]
                    )
                if len(result) >= 60:
                    return result
        return result
    if a == "coverage":
        rows = [r for r in lib.coverage if b["query"].lower() in str(r).lower()]
        if b.get("csv"):
            csvfile(
                root / "Coverage.csv",
                [["Issue", "Card", "Variant", "Name", "Set"]] + rows,
            )
        return [len(rows), rows[b["offset"] : b["offset"] + 100]]
    if a == "open":
        target = root
        if b.get("exports"):
            exports.mkdir(exist_ok=True)
            target = exports if b.get("all") else export_folder(b.get("id"))
        showfolder(target)
        return str(target)
    if a == "clearHistory":
        remaining = [j for j in jobs if j["state"] in ("pending", "running")]
        removed = len(jobs) - len(remaining)
        # Preserve worker references, validated package fingerprints and binder data.
        put("jobs", remaining)
        jobs[:] = remaining
        return removed
    if a == "pause":
        paused = not paused
        put("paused", paused)
        return
    if a in ["cancel", "retry"]:
        for j in jobs:
            if b.get("id") and j["id"] != b["id"]:
                continue
            if a == "cancel" and j["state"] in ["running", "pending"]:
                j["state"] = "cancelled"
            if a == "retry" and j["state"] in ["cancelled", "failed"]:
                j.update(state="pending", error="")
        put("jobs", jobs)
        return
    if a == "cutouts":
        check(not busy and not any(j["state"] in ("pending", "running") for j in jobs),
              "Wait for the current queue")
        online(active)
        check(g in lib.names and o["contents"] == ["Sheets", "Calibration"], "Choose a collection")
        check(any(not e.get("empty") for e in choose(g,o)[0]["entries"]), "No matching cards")
        plan = dict(items=[(g,o)], kind=None, members=[], pages=0, mb=0,
                    free=shutil.disk_usage(root).free, samples=0)
        return action("run", {})
    if a == "plan":
        check(
            not any(j["state"] in ("running", "pending") for j in jobs),
            "Wait for the existing batch to finish first",
        )
        if b.get("allSaved"):
            launch(lambda: estimate(list(prefs["history"]), None, True))
            return
        keys = (
            [g]
            if g
            else (
                list(get("report", {}).get("affected", {}))
                if b.get("affected")
                else [k for k in lib.names if k.startswith(("Pokémon/", "Artists/"))]
            )
        )
        kind = b.get("kind")
        if kind in ("Pokémon", "Artists", "Both"):
            if kind != "Both":
                keys = [k for k in keys if k.startswith(kind + "/")]
        else:
            kind = None
        launch(lambda: estimate(keys, o, b.get("force"), kind))
        return
    if a == "run":
        check(plan and not busy, "Plan again")
        check(plan["mb"] < plan["free"], "Insufficient space")
        if plan["kind"]:
            put("bundle", dict(kind=plan["kind"], members=plan["members"]))
            put("bundleName", plan["kind"])
        for k, settings in plan["items"]:
            jobs.append(
                dict(
                    id=uuid4().hex,
                    g=k,
                    title=lib.names[k],
                    state="pending",
                    o=settings,
                    snapshot=active["catalog_sha256"],
                )
            )
        plan = None
        put("jobs", jobs)
        return
    check(not busy, "Please wait for the current check")
    if a == "review":
        data = choose(g, o)[0]
        check(data.get("review") == b["hash"] and b["hash"], "Review changed. Reopen the collection.")
        if data.get("reviewed"):
            prefs["reviews"].pop(g, None)
        else:
            prefs["reviews"][g] = b["hash"]
    elif a == "form":
        c = b["card"]
        v = b["value"].strip()
        if v:
            prefs["corrections"][c] = v
        else:
            prefs["corrections"].pop(c, None)
            v = form(lib.cards[c]["english_name"] or lib.cards[c]["name"])
        for e in lib.entries[c]:
            e["filters"]["form"] = v
        lib.options["form"].add(v)
    elif a == "save":
        if g:
            prefs["options"][g] = o
        else:
            prefs["globalOptions"] = o
    elif a == "custom":
        if b.get("source") and not b["source"].startswith("Custom/"):
            selected = choose(b["source"], o)[0]
            o = dict(
                o,
                filters={"selection": "picked"},
                plus=[
                    k
                    for e in selected["entries"]
                    if not e.get("empty")
                    for k in [e["id"], *e.get("others", [])]
                ],
            )
        g = "Custom/" + uuid4().hex
        prefs["custom"][g] = b["title"]
        prefs["options"][g] = o
        customs()
    elif a == "owned":
        owned = set(prefs["owned"])
        owned.symmetric_difference_update([b["id"]])
        prefs["owned"] = sorted(owned)
    elif a == "backup":
        (root / "Backup.json").write_text(json.dumps(prefs, ensure_ascii=False), "utf8")
    elif a == "restore":
        check(not any(j["state"] == "running" for j in jobs), "Wait for exports")
        copy = json.loads((root / "Backup.json").read_text("utf8"))
        copy.setdefault("reviews", {})
        copy.setdefault("cameoChoices", {})
        check(copy.keys() == prefs.keys(), "Wrong backup")
        put("beforeRestore", prefs)
        prefs = copy
        lib = Library(active, prefs["corrections"]) if active else None
        if lib:
            lib.apply_cameos(prefs["cameoChoices"])
        customs()
    elif a == "csv":
        csvfile(
            root / "Ownership.csv",
            [["card_id", "variant_id", "owned"]]
            + [
                [*json.loads(e["id"]), int(e["id"] in setowned)]
                for setowned in [set(prefs["owned"])]
                for rows in lib.entries.values()
                for e in rows
            ],
        )
    elif a == "load":
        with (root / "Ownership.csv").open(encoding="utf-8-sig") as f:
            owned = set(prefs["owned"])
            for row in csv.DictReader(f):
                k = key(row["card_id"], row["variant_id"] or None)
                (owned.add if row["owned"] == "1" else owned.discard)(k)
            prefs["owned"] = list(owned)
    else:
        raise ValueError("Unknown action")
    plan = None
    save()
    return g


thumb_slots = threading.BoundedSemaphore(3)


@functools.lru_cache(maxsize=120)
def thumbnail(loc, digest, size=240):
    check(loc[2] < 40000000, "Large picture")
    raw = io.BytesIO()
    stream(loc, digest, raw)
    return feeds.decode(raw.getvalue(), size)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, b, typ="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        large = self.path.startswith("/" + token + "/detail/")
        if large or self.path.startswith("/" + token + "/card/"):
            try:
                k = unquote(self.path.split("/")[-1])
                card, variant = json.loads(k)
                current = lib
                entry = next(e for e in current.entries.get(card, []) if e["id"] == k)
                with thumb_slots:
                    self.reply(thumbnail(tuple(current.lib["files"][entry["image"]]), entry["sha"], 1400 if large else 240), "image/jpeg")
            except Exception:
                self.send_error(404)
            return
        if self.path.startswith("/" + token + "/portrait/"):
            try:
                dex = int(self.path.split("/")[-1])
                self.reply(lib.portrait(dex), "image/jpeg")
            except Exception:
                self.send_error(404)
            return
        if self.path != "/" + token:
            return self.send_error(404)
        self.reply((asset / "index.html").read_bytes(), "text/html")

    def do_POST(self):
        if self.path != "/" + token or self.headers.get("X-Folio") != "1":
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            check(n <= 8000000, "Too large")
            b = json.loads(self.rfile.read(n))
            with lock:
                resp = dict(value=action(b["a"], b))
        except Exception as e:
            traceback.print_exc()
            resp = dict(error=str(e))
        self.reply(json.dumps(resp, ensure_ascii=False).encode())


if __name__ == "__main__":
    if os.name == "nt":
        import msvcrt

        guard = open(root / "session.lock", "a+b")
        guard.seek(0)
        try:
            msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            old = get("session", "")
            if re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+/[a-zA-Z0-9_-]+", old):
                webbrowser.open(old)
            sys.exit()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = "http://127.0.0.1:" + str(server.server_port) + "/" + token
    put("session", url)
    threading.Thread(target=worker, daemon=True).start()
    if "--test" in sys.argv:
        print(url, flush=True)
    else:
        webbrowser.open(url)
    server.serve_forever()
