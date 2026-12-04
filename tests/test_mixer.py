"""Voice and site noise become steady 20 ms slices, and an interruption is immediate."""
import struct

from line.mixer import FRAME_BYTES, Mixer, site_noise

QUIET = b"\x00\x00" * 8000                      # one second of silence, 8 kHz 16-bit
LOUD = struct.pack("<160h", *[12000] * 160)     # 20 ms of a steady loud level
ULAW_SILENCE = 0xFF


def level(frame):
    """Decode mu-law by the published formula, so the test doesn't reuse the encoder."""
    total = 0
    for b in frame:
        b = ~b & 0xFF
        v = (((b & 0x0F) << 3) + 0x84 << ((b & 0x70) >> 4)) - 0x84
        total += v
    return total / len(frame)


def test_a_frame_is_20_ms_of_phone_audio_even_when_nobody_talks():
    m = Mixer(QUIET)
    frame = m.next_frame()
    assert len(frame) == FRAME_BYTES == 160
    assert set(frame) == {ULAW_SILENCE}


def test_noise_keeps_going_between_his_sentences_and_past_the_end_of_the_loop():
    noise = site_noise(seconds=1)
    m = Mixer(noise)
    frames = [m.next_frame() for _ in range(150)]          # 3 s from a 1 s loop
    assert all(level(f) > 0 for f in frames)
    assert frames[50:100] == frames[:50]
    assert len(set(frames[:50])) == 50


def test_voice_comes_out_at_its_own_level_then_stops():
    m = Mixer(QUIET)
    m.say(LOUD)
    assert abs(level(m.next_frame()) - 12000) < 400
    assert level(m.next_frame()) == 0


def test_cutting_in_drops_the_rest_and_says_how_much_was_sent():
    m = Mixer(QUIET)
    m.say(LOUD * 10)
    m.next_frame(); m.next_frame(); m.next_frame()
    assert m.talking
    assert m.stop_talking() == 60                # milliseconds of voice that had gone out
    assert not m.talking
    assert level(m.next_frame()) == 0


def test_each_reply_counts_its_own_time():
    m = Mixer(QUIET)
    m.say(LOUD); m.next_frame(); m.next_frame()
    assert m.stop_talking() == 20
    m.say(LOUD * 2); m.next_frame()
    assert m.stop_talking() == 20


def test_half_a_sample_from_the_network_does_not_turn_voice_into_noise():
    m = Mixer(QUIET)
    m.say(LOUD[:101]); m.say(LOUD[101:])
    assert abs(level(m.next_frame()) - 12000) < 400


def test_two_loud_sounds_together_clip_instead_of_wrapping_round():
    m = Mixer(struct.pack("<8000h", *[30000] * 8000))
    m.say(struct.pack("<160h", *[30000] * 160))
    assert level(m.next_frame()) > 30000


def test_noise_level_zero_is_silence_and_lower_is_quieter():
    noise = site_noise(seconds=1)
    total = lambda lv: sum(level(f) for f in (lambda m: [m.next_frame() for _ in range(50)])(Mixer(noise, lv)))
    assert total(0) == 0
    assert 0 < total(0.3) < total(1.0)


def test_paused_voice_waits_while_the_noise_goes_on_then_picks_up_where_it_was():
    m = Mixer(struct.pack("<8000h", *[500] * 8000))
    m.say(LOUD * 2); m.next_frame()
    m.paused = True
    assert abs(level(m.next_frame()) - 500) < 30
    m.paused = False
    assert level(m.next_frame()) > 11000
    assert m.stop_talking() == 40


def test_stopping_also_ends_a_pause():
    m = Mixer(QUIET)
    m.say(LOUD); m.paused = True; m.stop_talking(); m.say(LOUD)
    assert level(m.next_frame()) > 11000


def test_the_noise_can_change_in_the_middle_of_a_call():
    m = Mixer(struct.pack("<8000h", *[8000] * 8000))
    assert level(m.next_frame()) > 7000
    m.noise_level = 0
    assert level(m.next_frame()) == 0
