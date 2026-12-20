# Chan Wars 2 in a browser

## Host the game

Extract [Chan_Wars-1.1.0-web.zip](https://github.com/SirDanielIII/Chan_Wars/releases/download/1.1.0/Chan_Wars-1.1.0-web.zip) (389.5 MiB) into an empty public folder such as `/games/chan-wars/` on your site. Keep the subfolders and filename capitalization intact. If you built the game locally, upload the contents of `web/dist/`. When replacing an older build, refresh any cached files on your host.

```html
<iframe
  title="Chan Wars 2: Electric Boogaloo"
  src="/games/chan-wars/"
  loading="lazy"
  style="display:block;width:100%;aspect-ratio:16/9;border:0">
</iframe>
```

Serve the folder over HTTPS. The host should serve `.wasm` as `application/wasm`, `.js` and `.mjs` as JavaScript, and allow direct downloads of the `.data`, `.whl` and `.zip` files. If the host rewrites unknown URLs to a default HTML page, exclude the game folder from that rule.

The web build includes all 133 files from the desktop game's `resources/` folder byte for byte. The ZIP uses lossless level 9 compression. All artwork keeps its original resolution, and the 47 WAVs and two MP3s keep their original encoding.

The game starts automatically when the iframe loads. The web config ships with `fast_boot: true` and `skip_intro: false`. The original boot sequence and intro lead to the in-game menu. Browsers that restrict autoplay may keep sound muted until the player clicks or taps inside the game.

On a first visit, startup downloads about 147 MiB of code, artwork and fonts before HTTP compression. Music and sound effects load on demand. Check that your host can serve individual WAV files up to 56 MiB. The example uses `loading="lazy"` to defer the download until the game is near the viewport.

The game uses the original 1600 × 900 coordinates and scales to fit its frame. A wide layout works best. Options are saved in browser storage where available. The web menus omit Quit and Fullscreen.

## Local preview

For a fresh checkout, extract the web ZIP into `web/dist/` or run the build below first. Then run this from the repository root and open [the embedded preview](http://127.0.0.1:8732/preview.html).

```sh
python -m http.server 8732 --bind 127.0.0.1 --directory web
```

## Rebuild after changing the game

Use Python 3.10+ and an activated Emscripten SDK with `EMSDK` set. Run from the repository root. Each build replaces the generated `web/dist/` folder and `web/Chan_Wars-1.1.0-web.zip`.

```sh
python web/build.py
```

The builder uses the SDK's `file_packager.py` and a precompiled [Pyodide](https://github.com/pyodide/pyodide/tree/0.29.2) WebAssembly runtime. It downloads runtime files from jsDelivr and license files from GitHub on the first build. Subsequent builds reuse `.cache/`. The output is self-contained. No Python installation or CDN connection is required to play.

The builder converts the game's frame loops to generators in the packaged copy. `browser.py` connects timers, input and settings to the browser. `audio.js` implements the game's sound channels with Web Audio. The desktop Python files, source art and WAV files stay unchanged.

The original audio credits are in `resources/song_credits.txt`. The runtime folder includes license texts and the original [pygame-ce](https://github.com/pygame-community/pygame-ce) and [PyYAML](https://github.com/yaml/pyyaml) wheels.
