"""Builds dist/LoupeSetup.exe: the program with everything it needs, the licences, and the setup program in front.

venv/Scripts/python installer/release.py [--pack]     --pack: only pack the program folder that is already built
"""
import ctypes as C
import importlib.metadata as md
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK, DIST = ROOT / "data" / "build", ROOT / "dist"
APP = WORK / "app" / "Loupe"
sys.path.insert(0, str(ROOT))
from loupe import __version__  # noqa: E402

SPEC = '''
import sys
from PyInstaller.utils.hooks import collect_submodules, collect_data_files, collect_dynamic_libs
skip = ["tkinter", "torch", "transformers", "scipy", "matplotlib", "playwright", "huggingface_hub", "tokenizers", "sympy", "IPython", "pytest", "setuptools", "pip",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "gi", "onnxruntime.transformers", "onnxruntime.quantization", "onnxruntime.tools", "yt_dlp", "youtube_dl"]
a = Analysis([r"{work}/run_loupe.py"], pathex=[r"{root}"], datas=[(r"{root}/loupe/ui", "loupe/ui"), (r"{root}/loupe/look.npz", "loupe")],
             hiddenimports=collect_submodules("uvicorn") + ["webview.platforms.winforms", "webview.platforms.edgechromium", "clr"], excludes=skip + ["gallery_dl"])
g = Analysis([r"{work}/run_gallery.py"], hiddenimports=collect_submodules("gallery_dl.extractor") + collect_submodules("gallery_dl.downloader") + collect_submodules("gallery_dl.postprocessor"), excludes=skip)
pa, pg = PYZ(a.pure), PYZ(g.pure)
ea = EXE(pa, a.scripts, exclude_binaries=True, name="Loupe", console=False, icon=r"{root}/loupe/ui/loupe.ico", version=r"{work}/version.txt", upx=False)
eg = EXE(pg, g.scripts, exclude_binaries=True, name="gallery-dl", console=True, upx=False)
COLLECT(ea, a.binaries, a.datas, eg, g.binaries, g.datas, name="Loupe", upx=False)
'''
VERSION = '''VSVersionInfo(ffi=FixedFileInfo(filevers=({n}, 0), prodvers=({n}, 0), mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
  kids=[StringFileInfo([StringTable("040904B0", [StringStruct("FileDescription", "Loupe"), StringStruct("ProductName", "Loupe"), StringStruct("FileVersion", "{v}"), StringStruct("ProductVersion", "{v}")])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])'''


def licences():
    """The licence of every package that ends up in the program."""
    used = {p.name.split("-")[0].lower().replace("_", "-") for p in APP.rglob("*.dist-info")}
    out = ["Loupe uses the work of many people. Thank you. Their licences follow.", "",
           "gallery-dl.exe is a program of its own under the GNU General Public License 2. Loupe starts it for pages you add. You may replace it with your own build.",
           f"Its source code: https://github.com/mikf/gallery-dl/tree/v{md.version('gallery-dl')}", "",
           "The matching model is CLIP ViT-L/14 by OpenAI (MIT), as ONNX files by Xenova: https://huggingface.co/Xenova/clip-vit-large-patch14",
           "The look score is the LAION improved aesthetic predictor (Apache-2.0): https://github.com/christophschuhmann/improved-aesthetic-predictor", ""]
    not_in = {"playwright", "scipy", "sympy", "mpmath", "huggingface-hub", "hf-xet", "tokenizers", "pip", "setuptools", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
              "pywin32-ctypes", "greenlet", "httpx", "httpx2", "httpcore", "httpcore2", "tqdm", "fsspec", "filelock", "pyee"}
    n = 0
    for d in sorted(md.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = d.metadata["Name"].lower().replace("_", "-")
        if name in not_in and name not in used:
            continue
        files = [f for f in d.files or [] if re.search(r"(licen[sc]e|copying|notice|thirdparty)", f.name, re.I) and f.suffix.lower() in ("", ".txt", ".md", ".rst", ".apache", ".bsd")]
        body = [f.locate().read_text("utf8", "replace").strip() for f in files if f.locate().is_file()]
        short = d.metadata.get("License-Expression") or (d.metadata.get("License") or "").splitlines()[:1] or ""
        out += ["=" * 80, f"{d.metadata['Name']} {d.version} ({short if isinstance(short, str) else short[0]})", d.metadata.get("Home-page") or "", "", *body, ""]
        n += 1
    py = Path(sys.base_prefix) / "LICENSE.txt"
    out += ["=" * 80, f"Python {sys.version.split()[0]}", "", py.read_text("utf8", "replace") if py.exists() else "https://docs.python.org/3/license.html", ""]
    (APP / "licences.txt").write_text("\n".join(out), "utf8", newline="\r\n")
    return n


def squeeze(d):
    cab = C.WinDLL("cabinet", use_last_error=True)
    h, n = C.c_void_p(), C.c_size_t()
    assert cab.CreateCompressor(5, None, C.byref(h)), C.get_last_error()
    b = C.create_string_buffer(len(d) + 65536)
    assert cab.Compress(h, d, C.c_size_t(len(d)), b, C.c_size_t(len(b)), C.byref(n)), C.get_last_error()
    cab.CloseCompressor(h)
    return b.raw[:n.value]


def check(d):
    import numpy as np
    h, m = 0xcbf29ce484222325, (1 << 64) - 1
    for v in np.frombuffer(d + bytes(-len(d) % 8), "<u8").tolist():
        h = ((h ^ v) * 0x100000001b3) & m
        h = ((h << 5) | (h >> 59)) & m
    return h


def private(d):
    """The compiler writes the folder of this user into the program. The name goes out, the length stays."""
    n = Path.home().name
    for c in ("utf8", "utf-16le"):
        d = d.replace(n.encode(c), ("x" * len(n)).encode(c))
    return d


def main():
    cargo = (ROOT / "installer" / "Cargo.toml").read_text("utf8")
    assert f'version = "{__version__}"' in cargo, "installer/Cargo.toml has another version than loupe/__init__.py"
    if "--pack" not in sys.argv:
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        (WORK / "run_loupe.py").write_text("from loupe.app import main\nmain()\n")
        (WORK / "run_gallery.py").write_text("import sys\nfrom gallery_dl import main\nsys.exit(main())\n")
        (WORK / "version.txt").write_text(VERSION.format(n=__version__.replace(".", ", "), v=__version__))
        (WORK / "loupe.spec").write_text(SPEC.format(root=ROOT.as_posix(), work=WORK.as_posix()), "utf8")
        r = subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", str(WORK / "app"), "--workpath", str(WORK / "tmp"), str(WORK / "loupe.spec")], cwd=WORK)
        assert r.returncode == 0, "PyInstaller stopped"
        subprocess.run(["cargo", "build", "--release", "--quiet", "--target-dir", str(ROOT / "data" / "setup-target")], cwd=ROOT / "installer", check=True)
    n = licences()
    raw = bytearray()
    files = sorted((p for p in APP.rglob("*") if p.is_file()), key=lambda p: (p.suffix, p.as_posix()))  # like beside like packs smaller
    for p in files:
        name, d = p.relative_to(APP).as_posix().encode(), p.read_bytes()
        raw += struct.pack("<Q", len(name)) + name + struct.pack("<Q", len(d)) + d
    raw = bytes(raw)
    z = squeeze(raw)
    DIST.mkdir(exist_ok=True)
    out = DIST / "LoupeSetup.exe"
    out.write_bytes(private((ROOT / "data" / "setup-target" / "release" / "loupe-setup.exe").read_bytes()) + z + struct.pack("<QQQ", len(z), len(raw), check(raw)) + b"LOUPEPK1")
    print(f"{out.name}: {out.stat().st_size / 1e6:.1f} MB for {len(raw) / 1e6:.0f} MB in {len(files)} files, licences of {n} packages")


if __name__ == "__main__":
    main()
