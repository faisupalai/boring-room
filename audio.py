"""Synth sound effects with WebAudio (no audio files)."""
import random
from js import window
from pyodide.ffi import create_once_callable


class Audio:
    def __init__(self):
        self.ac = None
        self._bufs = {}

    def on(self):
        """Create / resume the AudioContext (must be called from a user gesture)."""
        try:
            if self.ac is None:
                ctor = getattr(window, "AudioContext", None) or getattr(window, "webkitAudioContext", None)
                self.ac = ctor.new()
            if self.ac.state == "suspended":
                self.ac.resume()
        except Exception:
            self.ac = None

    def noise(self, dur, freq, gain):
        ac = self.ac
        if ac is None:
            return
        buf = self._bufs.get(dur)                      # noise bursts are cached per duration
        if buf is None:
            n = int(ac.sampleRate * dur)
            buf = ac.createBuffer(1, n, ac.sampleRate)
            data = [(random.random() * 2 - 1) * (1 - i / n) ** 3 for i in range(n)]
            buf.copyToChannel(window.Float32Array.new(data), 0)
            self._bufs[dur] = buf
        src = ac.createBufferSource()
        flt = ac.createBiquadFilter()
        g = ac.createGain()
        src.buffer = buf
        flt.type = "lowpass"
        flt.frequency.value = freq
        g.gain.value = gain
        src.connect(flt).connect(g).connect(ac.destination)
        src.start()

    def tone(self, freq, dur, kind="square", gain=.12):
        ac = self.ac
        if ac is None:
            return
        o = ac.createOscillator()
        g = ac.createGain()
        o.type = kind
        o.frequency.value = freq
        g.gain.setValueAtTime(gain, ac.currentTime)
        g.gain.exponentialRampToValueAtTime(.001, ac.currentTime + dur)
        o.connect(g).connect(ac.destination)
        o.start()
        o.stop(ac.currentTime + dur)

    # ---- named effects ----
    def shot(self): self.noise(.2, 2800, .9)
    def empty(self): self.tone(1400, .04, "square", .08)
    def beep(self, f=660): self.tone(f, .2, "square", .12)
    def kill(self): self.tone(180, .15, "triangle", .18)
    def efire(self): self.noise(.12, 1600, .35)
    def tick(self): self.tone(1800, .02, "square", .03)

    def hurt(self):
        self.noise(.35, 300, 1)
        self.tone(80, .3, "sawtooth", .2)

    def reload(self):
        self.tone(1200, .04)
        window.setTimeout(create_once_callable(lambda: self.tone(700, .06)), 90)

    def stamp(self):
        self.noise(.25, 220, 1.2)
        self.tone(65, .3, "sine", .5)
