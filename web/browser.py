"""Browser-only frame, input and timer adapters for the packaged game."""
import json
import sys
import pygame as pg
import web_mixer
from js import performance, window
from pyodide.ffi import JsException


class Channel:
    # The game's fade tracker needs hashable Python channel identities.
    def __init__(self, index):
        self.channel = web_mixer.Channel(index)

    def __getattr__(self, name):
        return getattr(self.channel, name)


class Mixer:
    Sound = web_mixer.Sound
    Channel = Channel


pg.mixer = Mixer
sys.path.insert(0, "/game")
from bin.classes.config_manager import Config
from main import main

# Remember options across page loads when the iframe can use storage.
# Only the browser's virtual filesystem is affected.
storage_key = "chan-wars:1.1:settings"
save_file = Config.save_settings
try:
    saved = window.localStorage.getItem(storage_key)
    if saved:
        main.config.load_global_conf()
        main.config.global_conf["settings"] = json.loads(saved)
        save_file(main.config.global_conf)
except (JsException, ValueError):
    pass


def save_options(config):
    save_file(config)
    try:
        window.localStorage.setItem(storage_key, json.dumps(config["settings"]))
    except JsException:
        pass


Config.save_settings = staticmethod(save_options)
frames = main.handler()
pointer = (0, 0)
pg.mouse.get_pos = lambda: pointer
last_tick = performance.now()


def point(x, y, button):
    global pointer
    pointer = (int(x), int(y))
    if button:
        kind = pg.MOUSEBUTTONDOWN if button == 1 else pg.MOUSEBUTTONUP
        pg.event.post(pg.event.Event(kind, button=1, pos=pointer))


def frame():
    global last_tick
    now = performance.now()
    # Pygame's threaded SDL timers aren't available in this build. Limit
    # catch-up after the tab has been in the background.
    if now - last_tick > 150:
        last_tick = now - 150
    while now - last_tick >= 10:
        pg.event.post(pg.event.Event(pg.USEREVENT))
        last_tick += 10
    try:
        next(frames)
    except (StopIteration, SystemExit):
        return 0
    return main.config.FPS
