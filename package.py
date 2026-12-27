"""python package.py python-3.12.10-embed-amd64.zip windows-wheels output.zip"""

from pathlib import Path
import sys, zipfile

runtime, wheels, out = sys.argv[1:]
with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
    for f in Path(".").iterdir():
        if f.suffix in (".py", ".md", ".txt", ".cmd", ".html") or f.name in [
            "PocketArchive-LICENSE",
            "Print.ttf",
            "portraits.json",
            "species.json",
            ".gitignore",
        ]:
            z.write(f, "Folio/" + f.name)
    for p in [runtime, *Path(wheels).glob("*.whl")]:
        with zipfile.ZipFile(p) as src:
            for f in src.namelist():
                if f.endswith("/") or f.endswith("._pth"):
                    continue
                z.writestr("Folio/runtime/" + f, src.read(f))
    z.writestr("Folio/runtime/python312._pth", "python312.zip\n.\n..\nimport site\n")
with zipfile.ZipFile(out) as z:
    assert not z.testzip()
