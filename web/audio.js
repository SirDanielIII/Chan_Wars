// The game uses mixer channels for both blips and looping tracks. Decode
// effects once, and release long tracks when their channels finish.
export function mixer(context) {
  const effects = new Map();

  function load(url) {
    return fetch(url).then(response => {
      if (!response.ok) throw new Error("Audio unavailable: " + url);
      return response.arrayBuffer();
    }).then(bytes => context.decodeAudioData(bytes));
  }

  class Channel {
    volume = 1;
    active = null;
    muted = false;

    get_busy() { return !!this.active; }
    pause() { this.muted = true; this.applyVolume(); }
    unpause() { this.muted = false; this.applyVolume(); }
    set_volume(value) { this.volume = value; this.applyVolume(); }

    applyVolume() {
      const item = this.active;
      if (item && !item.fading) {
        const value = this.muted ? 0 : this.volume * item.sound.volume;
        if (item.gain.gain.value !== value) item.gain.gain.value = value;
      }
    }

    async play(sound, loops = 0) {
      // A suspended context would replay all of the intro effects on the
      // first click. Only keep the current looping music ready to start.
      if (loops !== -1 && context.state === "suspended") return;
      this.active?.source?.stop();
      const item = {sound, gain: context.createGain()};
      this.active = item;
      this.applyVolume();
      try {
        if (loops !== -1 && !effects.has(sound.url)) effects.set(sound.url, load(sound.url));
        const buffer = await (effects.get(sound.url) ?? load(sound.url));
        if (this.active !== item) return;
        const source = context.createBufferSource();
        item.source = source;
        source.buffer = buffer;
        source.loop = loops === -1;
        source.connect(item.gain).connect(context.destination);
        source.onended = () => { if (this.active === item) this.active = null; };
        source.start();
      } catch (error) {
        console.warn(error);
        if (this.active === item) this.active = null;
      }
    }

    fadeout(ms) {
      const item = this.active;
      if (!item || item.fading) return;
      if (!item.source || context.state === "suspended") {
        item.source?.stop();
        this.active = null;
        return;
      }
      item.fading = true;
      const end = context.currentTime + ms / 1000;
      item.gain.gain.setValueAtTime(item.gain.gain.value, context.currentTime);
      item.gain.gain.linearRampToValueAtTime(0, end);
      item.source.stop(end);
    }
  }

  const channels = Array.from({length: 24}, () => new Channel());
  return {
    Channel: index => channels[index],
    Sound: path => ({
      url: path.replace(/^.*\/resources\//, "resources/"),
      volume: 1,
      set_volume(value) { this.volume = value; }
    })
  };
}
