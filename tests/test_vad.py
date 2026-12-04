"""Noticing that somebody is talking: real speech dips between syllables, and lines hiss."""
import random

from line.mixer import ULAW
from line.vad import PCM, VoiceDetector
from tests.test_call import HUMAN, human

SILENCE = b"\xff" * 160


def slices(sound):
    return [sound[i:i + 160] for i in range(0, len(sound) - 159, 160)]


def scaled(sound, by):
    return bytes(ULAW[int(PCM[b] * by) + 32768] for b in sound)


def notices_after(sound, **kw):
    """Milliseconds until it's sure, or None."""
    d = VoiceDetector(**kw)
    for i, s in enumerate(slices(sound)):
        d.hear(s)
        if d.sure:
            return (i + 1) * 20


def dipping():
    """60 ms of voice, 60 ms of almost nothing, as between syllables."""
    return b"".join(s if i % 6 < 3 else scaled(s, 0.03) for i, s in enumerate(slices(HUMAN)))


def test_a_steady_voice_is_noticed_within_300_ms():
    assert notices_after(HUMAN) <= 300


def test_a_voice_that_dips_between_syllables_is_noticed_nearly_as_fast():
    assert notices_after(dipping()) <= 350


def test_silence_hiss_and_a_click_are_not_a_voice():
    r = random.Random(1)
    hiss = bytes(ULAW[int(r.gauss(0, 60)) + 32768] for _ in range(16000))
    click = SILENCE * 10 + scaled(HUMAN[:320], 1) + SILENCE * 40
    assert [notices_after(s) for s in (SILENCE * 100, hiss, click)] == [None, None, None]


def test_a_quiet_voice_is_still_a_voice():
    assert notices_after(scaled(HUMAN, 0.2)) <= 300


def test_it_knows_how_long_they_have_been_quiet_and_is_ready_for_the_next_time():
    d = VoiceDetector()
    for s in slices(HUMAN) + [SILENCE] * 60:
        d.hear(s)
    assert not d.sure and 40 <= d.quiet_for <= 60
    again = [d.hear(s) or d.sure for s in slices(human(400))]
    assert again.index(True) < 16


def test_a_slice_of_the_wrong_size_is_ignored():
    d = VoiceDetector()
    d.hear(b""); d.hear(b"\x00" * 37)
    assert not d.sure
