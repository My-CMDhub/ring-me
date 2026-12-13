"""Turns Dave's voice plus site noise into steady 20 ms slices of phone audio.

Sending slice by slice, instead of whole sentences ahead, means an interruption is instant and we know how much had gone out.
Audio in is 8 kHz, 16-bit, mono. Audio out is the 8 kHz mu-law that Twilio Media Streams expects.
"""
import math
import random
import struct
from array import array
from functools import lru_cache

RATE = 8000
FRAME = RATE // 50          # samples in 20 ms
FRAME_BYTES = FRAME         # mu-law is one byte a sample


def _ulaw(v):
    sign = 0x80 if v < 0 else 0
    v = min(abs(v), 32635) + 0x84
    e = v.bit_length() - 8
    return ~(sign | e << 4 | (v >> e + 3) & 0x0F) & 0xFF


ULAW = bytes(_ulaw(v) for v in range(-32768, 32768))


class Leveller:
    """Evens out one line of speech: quiet words up, loud ones down, so none of them drowns in the noise.

    A synthetic voice swings about 35 dB between its softest and loudest sounds. `gain` is for saying it again, louder.
    `away` is for what he shouts to somebody else: turned from the phone, so duller and a little quieter.
    """
    TARGET = 4500               # where speech should sit, as an RMS level out of 32768
    STRENGTH = 0.7              # 0 does nothing, 1 makes everything equally loud
    MOST = 4.0                  # never lift by more than 12 dB, or breath and hiss come up too
    BLOCK = 40                  # samples, 5 ms
    LET_GO = 0.8                # a block: quick to turn down, slower (about 25 ms) to turn up
    CEILING = 20000             # above this, loud peaks are rounded off instead of cut flat

    def __init__(self, gain=1.0, away=False):
        self._away, self._dull = away, 0.0
        self._after, self._heard, self._gain, self._odd = gain, 0.0, 1.0, b""

    def __call__(self, pcm):
        pcm = self._odd + pcm
        whole = len(pcm) // 2 * 2
        self._odd = pcm[whole:]
        v, out = struct.unpack(f"<{whole // 2}h", pcm[:whole]), array("h")
        for i in range(0, len(v), self.BLOCK):
            block = v[i:i + self.BLOCK]
            now = math.sqrt(sum(x * x for x in block) / len(block))
            self._heard = max(now, self._heard * self.LET_GO + now * (1 - self.LET_GO))
            wanted = min(self.MOST, (self.TARGET / max(self._heard, 1.0)) ** self.STRENGTH)
            step = (wanted - self._gain) / len(block)
            for x in block:
                self._gain += step
                x *= self._gain * self._after
                if self._away:
                    self._dull += 0.45 * (x - self._dull)
                    x = 0.8 * self._dull
                out.append(self._rounded(x))
        return out.tobytes()

    def _rounded(self, x):
        over = abs(x) - self.CEILING
        if over <= 0:
            return int(x)
        room = 31000 - self.CEILING
        return int(math.copysign(self.CEILING + room * math.tanh(over / room), x))


class Mixer:
    def __init__(self, noise, noise_level=1.0):
        self._noise, self.noise_level = struct.unpack(f"<{len(noise) // 2}h", noise), noise_level
        self._at, self.paused = 0, False
        self._voice, self._odd = array("h"), b""
        self._sent = 0

    @property
    def talking(self):
        return len(self._voice) > 0

    @property
    def sent_ms(self):
        return self._sent * 1000 // RATE

    def say(self, pcm):
        pcm = self._odd + pcm
        whole = len(pcm) // 2 * 2
        self._odd = pcm[whole:]
        self._voice.extend(struct.unpack(f"<{whole // 2}h", pcm[:whole]))

    def stop_talking(self):
        """Drop what hasn't gone out. Returns the milliseconds of this reply that had, and starts the count again."""
        sent, self._sent = self.sent_ms, 0
        self._voice, self._odd, self.paused = array("h"), b"", False
        return sent

    def next_frame(self):
        voice = array("h")
        if not self.paused:
            voice, self._voice = self._voice[:FRAME], self._voice[FRAME:]
        self._sent += len(voice)
        out = bytearray(FRAME)
        for i in range(FRAME):
            v = int(self._noise[self._at] * self.noise_level) + (voice[i] if i < len(voice) else 0)
            self._at = (self._at + 1) % len(self._noise)
            out[i] = ULAW[max(-32768, min(32767, v)) + 32768]
        return bytes(out)


# One loop a call, picked by Dave: the first is the site of the first real call (13 Dec). All made in code, all well under him.
SITES = ({},
         {"seed": 11, "engine": 71, "beeper": False, "grinder": True},
         {"seed": 23, "engine": 110, "hammer": (.3, .32, .35, 1.8, 4.2)},
         {"seed": 42, "engine": None, "grinder": True, "hammer": (.6, .65, 3.0, 5.0)})


@lru_cache(maxsize=None)
def site_noise(seconds=40, seed=7, engine=92, beeper=True, grinder=False, hammer=(.42, .45, .5, 2.6, 3.4)):
    """A loop of building-site noise made in code: wind, an engine, a hammer, a reversing truck, an angle grinder. No recordings, no licences.

    `engine` is its hum in Hz, or None for none. `hammer` is the gaps between blows, in seconds, picked at random.
    """
    r, n = random.Random(seed), seconds * RATE
    x, wind = [0.0] * n, 0.0
    for i in range(n):
        t = i / RATE
        wind = .96 * wind + r.gauss(0, 1) * .28
        x[i] = wind * 1500 * (1 + .5 * math.sin(2 * math.pi * .25 * t))
        if engine:
            x[i] += 520 * math.sin(2 * math.pi * engine * t) + 380 * math.sin(2 * math.pi * 2 * engine * t)
        if beeper and 9 < t % 19 < 13 and t % 1 < .5:
            x[i] += 1500 * math.sin(2 * math.pi * 1150 * t)
        if grinder and 21 < t % 29 < 25:
            x[i] += 900 * math.sin(2 * math.pi * 2900 * t) * (.6 + .4 * math.sin(2 * math.pi * 7 * t))
    t = .3
    while t < seconds - .1:
        for j in range(int(.09 * RATE)):
            x[int(t * RATE) + j] += r.gauss(0, 1) * 8500 * math.exp(-j / (.014 * RATE))
        t += r.choice(hammer)
    return struct.pack(f"<{n}h", *(max(-32768, min(32767, int(v))) for v in x))
