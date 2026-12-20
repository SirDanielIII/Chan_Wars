"""Build a static browser copy of Chan Wars. Run with python web/build.py."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
DIST = WEB / "dist"
CACHE = WEB / ".cache"
PYODIDE = "0.29.2"


def runtime(dist):
    """Self-host the Emscripten Python runtime and both game dependencies."""
    folder = dist / "runtime"
    folder.mkdir(parents=True, exist_ok=True)

    def fetch(name, digest=None, url=None):
        source = CACHE / PYODIDE / name
        source.parent.mkdir(parents=True, exist_ok=True)
        if not source.exists():
            print("Downloading", name, flush=True)
            with urlopen(url or f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/{name}", timeout=90) as response:
                data = response.read()
            if digest and hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Bad download for {name}")
            source.write_bytes(data)
        shutil.copyfile(source, folder / name)

    for name in ["pyodide-lock.json", "pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip"]:
        fetch(name)
    lock = json.loads((folder / "pyodide-lock.json").read_text())
    for name in ("pygame-ce", "pyyaml"):
        package = lock["packages"][name]
        fetch(package["file_name"], package["sha256"])
    for name, path in {
        "Pyodide": f"pyodide/pyodide/{PYODIDE}/LICENSE",
        "Python": "python/cpython/v3.13.2/LICENSE",
        "pygame-ce": "pygame-community/pygame-ce/2.5.6/docs/LGPL.txt",
        "Emscripten": "emscripten-core/emscripten/4.0.9/LICENSE",
    }.items():
        fetch(f"{name}-LICENSE.txt", url="https://raw.githubusercontent.com/" + path)


def resources(dist):
    """Ship the desktop files verbatim, including the original WAVs and artwork."""
    preload = {}
    for src in sorted((ROOT / "resources").rglob("*")):
        if not src.is_file():
            continue
        relative = src.relative_to(ROOT)
        target = dist / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        # The game only opens images, fonts and audio. Web Audio fetches
        # sounds on demand, so only their names are needed at startup.
        if src.suffix.lower() in (".wav", ".mp3"):
            preload[relative.as_posix()] = 0
        elif src.suffix.lower() in (".png", ".jpg", ".ttf") and "slash" not in relative.parts:
            preload[relative.as_posix()] = src.stat().st_size
    return preload


def without_block(code, start, stop):
    """Remove a desktop-only block, failing the build if the menu has changed."""
    first = code.index(start)
    return code[:first] + code[code.index(stop, first):]


def browser_source(path):
    # Only the packaged copies yield to requestAnimationFrame. The original
    # menus and battles keep their local variables between frames.
    code = path.read_text(encoding="utf-8")
    if path.name == "main.py":
        code = re.sub(r"self.lvl = (self\.\w+\.run\(\))", r"self.lvl = yield from \1", code)
        code = code.replace("pg.mixer.pre_init(48000, -16, 2, 256)", "")
        code = code.replace("pg.mixer.set_num_channels(24)", "")
    if "pg.display.update()" in code:
        code = code.replace("pg.display.update()", "pg.display.update()\n            yield")
        code = re.sub(r"self.clock.tick\([^)]+\)", "self.clock.tick()", code)
        code = code.replace("pg.time.set_timer(milliseconds, 10)", "# Browser supplies 10 ms ticks.")
    if path.name == "main_menu.py":
        code = without_block(code, "if self.b_quit.check_click", "if self.transition_out")
        code = re.sub(r"(?m)^ +self.b_quit = .*\n", "", code)
        code = code.replace(", self.b_quit]", "]").replace("100, 750, 300,", "100, 750, 650,")
    if path.name == "buttons.py":
        # Pygame-CE's font surfaces include extra space below these glyphs.
        # Crop each static label once and center only its visible pixels.
        code = code.replace("self.text_stroke = stroke2", """self.text_stroke = stroke2
        label = text_font.render(text, True, text_clr)
        self.label = label.subsurface(label.get_bounding_rect())""")
        code = re.sub(r"draw_text_center\(self\.text, .*",
                      "self.canvas.blit(self.label, self.label.get_rect(center=self.rect.center))", code)
    if path.name == "options.py":
        code = without_block(code, '"FULLSCREEN": OptionsButton', '"SKIP_INTRO": OptionsButton')
        code = without_block(code, 'case "FULLSCREEN":', 'case "SKIP_INTRO":')
        code = re.sub(r'(?m)^ +self.buttons_settings\["FULLSCREEN"\].*\n', "", code)
        for row in (4, 6, 8):
            pos = "self.align_02_x, self.align_y + self.button_size * "
            code = code.replace(pos + str(row), pos + str(row - 2))
    if path.name == "boot.py":
        code = without_block(code, "if self.config.fullscreen:", "if self.config.skip_intro:")
    if path.name == "audio.py":
        code = code.replace("self.update_song = True", "self.update_song = False")
    if path.name in ("main.py", "typewriter.py"):
        code = code.replace("pg.init()", "pg.display.init()")
    compile(code, str(path), "exec")
    return code


def package(stage, dist):
    for src in [ROOT / "main.py", *sorted((ROOT / "bin").rglob("*.py")), *sorted((ROOT / "configuration").rglob("*.yml"))]:
        dest = stage / src.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix == ".py":
            dest.write_text(browser_source(src), encoding="utf-8")
        elif src == ROOT / "configuration/config.yml":
            # Only the web copy defaults to Fast Boot.
            config, count = re.subn(rb"(?m)^(  fast_boot: )(?:true|false)\b", rb"\g<1>true", src.read_bytes())
            if count != 1:
                raise ValueError("Expected one fast_boot setting in config.yml")
            dest.write_bytes(config)
        else:
            shutil.copyfile(src, dest)
    shutil.copyfile(WEB / "browser.py", stage / "browser.py")
    sdk = Path(os.environ["EMSDK"])
    packager = sdk / "upstream/emscripten/tools/file_packager.py"
    # Pyodide has already initialized Emscripten. Mount the resulting data
    # using its file table instead of running a second module loader.
    subprocess.run([os.environ.get("EMSDK_PYTHON", "python"), str(packager), "game.data",
                    "--preload", "game@/game", "--js-output=game.js", "--separate-metadata"],
                   cwd=stage.parent, check=True)
    shutil.copyfile(stage.parent / "game.data", dist / "game.data")
    metadata = json.loads((stage.parent / "game.js.metadata").read_text())
    metadata["resources"] = resources(dist)
    (dist / "files.json").write_text(json.dumps(metadata), encoding="utf-8")


def build():
    CACHE.mkdir(exist_ok=True)
    archive = WEB / "Chan_Wars-1.1.0-web.zip"
    # Start clean so converted files from an older build cannot leak into the site.
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        dist = Path(tmp) / "dist"
        runtime(dist)
        package(Path(tmp) / "game", dist)
        for file in ("index.html", "game.js", "audio.js"):
            shutil.copyfile(WEB / file, dist / file)
        with ZipFile(Path(tmp) / archive.name, "w", ZIP_DEFLATED, compresslevel=9) as z:
            for src in sorted(dist.rglob("*")):
                if src.is_file():
                    z.write(src, src.relative_to(dist))
        if DIST.exists():
            if DIST.resolve() != DIST:
                raise ValueError(f"Unexpected build directory: {DIST.resolve()}")
            DIST.rename(Path(tmp) / "old-dist")
        dist.rename(DIST)
        (Path(tmp) / archive.name).replace(archive)
    print(f"Static site: {DIST}\nUpload archive: {archive}")


if __name__ == "__main__":
    build()
