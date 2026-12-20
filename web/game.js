import { mixer } from "./audio.js";

const canvas = document.querySelector("#canvas");
const input = document.querySelector("#input");
const cover = document.querySelector("#cover");
const play = document.querySelector("#play");
const status = document.querySelector("#status");

async function get(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path + " failed to load");
  return response;
}

async function loadResources(fs, resources) {
  const queue = [];
  let total = 0;
  let loaded = 0;
  for (const [url, size] of Object.entries(resources)) {
    const path = "/game/" + url;
    fs.mkdirTree(path.slice(0, path.lastIndexOf("/")));
    // Preserve directory order for the boss cards. Audio only needs a name
    // here because Web Audio fetches the original file when it plays.
    fs.writeFile(path, new Uint8Array(0));
    if (size) {
      queue.push([url, size]);
      total += size;
    }
  }

  async function download() {
    while (queue.length) {
      const [url, size] = queue.shift();
      const response = await get(url);
      const data = new Uint8Array(await response.arrayBuffer());
      if (data.byteLength !== size) throw new Error("Incomplete download of " + url);
      fs.writeFile("/game/" + url, data);
      loaded += size;
      status.textContent = "Loading artwork… " + Math.floor(100 * loaded / total) + "%";
    }
  }
  await Promise.all(Array.from({length: 4}, download));
  status.textContent = "";
}

async function start() {
  play.disabled = true;
  play.textContent = "Loading game…";
  const sound = new AudioContext();
  await sound.resume();
  const runtime = new URL("./runtime/", import.meta.url).href;
  const [py, files, bytes] = await Promise.all([
    import("./runtime/pyodide.mjs").then(m => m.loadPyodide({indexURL: runtime})),
    get("files.json").then(r => r.json()),
    get("game.data").then(r => r.arrayBuffer())
  ]);
  await py.loadPackage(["pygame-ce", "pyyaml"]);
  py.canvas.setCanvas2D(canvas);
  py.registerJsModule("web_mixer", mixer(sound));
  if (bytes.byteLength !== files.remote_package_size) throw new Error("Incomplete game download");
  const fs = py.FS;
  for (const {filename, start, end} of files.files) {
    fs.mkdirTree(filename.slice(0, filename.lastIndexOf("/")));
    fs.writeFile(filename, new Uint8Array(bytes, start, end - start));
  }
  await loadResources(fs, files.resources);
  play.textContent = "Starting game…";
  fs.chdir("/game");
  py.runPython(fs.readFile("browser.py", {encoding: "utf8"}));
  const frame = py.globals.get("frame");
  const point = py.globals.get("point");

  function pointer(event) {
    if (!event.isPrimary || event.button > 0) return;
    const box = input.getBoundingClientRect();
    const down = event.type === "pointerdown";
    if (down) {
      input.setPointerCapture(event.pointerId);
      if (sound.state === "suspended") sound.resume();
    }
    point((event.clientX - box.left) * 1600 / box.width,
          (event.clientY - box.top) * 900 / box.height,
          down ? 1 : event.type === "pointermove" ? 0 : 2);
  }
  for (const type of ["pointermove", "pointerdown", "pointerup", "pointercancel"]) {
    input.addEventListener(type, pointer);
  }
  cover.hidden = true;
  input.focus({preventScroll: true});
  let due = 0;
  function animate(now) {
    try {
      if (now >= due) {
        const fps = frame();
        if (!fps) {
          sound.close();
          location.reload();
          return;
        }
        due = Math.max(due + 1000 / fps, now);
      }
      requestAnimationFrame(animate);
    } catch (error) {
      sound.close();
      failed(error);
    }
  }
  requestAnimationFrame(animate);
}

function failed(error) {
  console.error(error);
  cover.hidden = false;
  play.disabled = false;
  play.textContent = "Reload";
  status.textContent = "The game couldn't load. Check your connection and try again.";
  play.onclick = () => location.reload();
}

play.onclick = () => start().catch(failed);
