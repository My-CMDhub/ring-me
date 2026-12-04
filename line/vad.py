"""Is the caller talking right now? Answered here in a fraction of a second, long before Deepgram has any words."""
import struct

import webrtcvad

from line.mixer import ULAW

PCM = [0] * 256                 # mu-law byte to 16-bit sample
for _v in range(32767, -32769, -1):
    PCM[ULAW[_v + 32768]] = _v


class VoiceDetector:
    """Feed it 20 ms slices of mu-law. `sure` after enough voice, `quiet_for` counts the slices since the last of it.

    Calibration for real phones, measured so far only on synthetic voices (results/cut_in.json):
      loud        how loud counts, as the average level of a slice out of 32768. Loud a moment ago is enough: speech dips.
      sure_after  slices of voice before we believe it. Lower is quicker, and lets more "mm-hm" through.
      strict      webrtcvad's own setting, 0 to 3.
    """
    def __init__(self, loud=300, sure_after=10, strict=3):
        self._vad, self._loud, self._sure_after = webrtcvad.Vad(strict), loud, sure_after
        self._recent, self._score, self.quiet_for = 0, 0, 0

    @property
    def sure(self):
        return self._score >= self._sure_after

    def hear(self, ulaw):
        if len(ulaw) != 160:
            return
        pcm = [PCM[b] for b in ulaw]
        self._recent = max(sum(map(abs, pcm)) / 160, self._recent * 0.85)
        voice = self._vad.is_speech(struct.pack("<160h", *pcm), 8000) and self._recent > self._loud
        self._score = min(self._score + 1, 2 * self._sure_after) if voice else max(0, self._score - 1)
        self.quiet_for = 0 if voice else self.quiet_for + 1
