"""One live phone call: what the caller hears, what they say, and who has the floor.

Four tasks run at once, each the only owner of its job:
  _send_sound     a slice of voice and noise every 20 ms, from the first moment to the last
  _take_sound     the caller's audio, to Deepgram and to the local voice detector
  _take_words     turns from Deepgram
  _play           the characters, one reply at a time

A character is any object with: voice, speed, noise, over, opening(), answer(text), heard(text, cut, played), silence(times),
cut_in(seconds), trouble(), deaf(), and may have wait_longer: seconds more before the first check-in, and ends_at: if it has one,
the call fills it in with when the line closes (time.monotonic()).
The words are theirs; this file never writes one. `played` is what became of each line of the reply: a Played per line.
"""
import asyncio
import base64
import binascii
import json
import logging
import re
import time
from contextlib import aclosing
from dataclasses import dataclass
from typing import NamedTuple

from line.mixer import RATE, Leveller, Mixer
from line.spend import OverBudget
from line.vad import VoiceDetector

log = logging.getLogger(__name__)
TICK = 0.02
LET_GO_AFTER = 20           # slices of quiet, 400 ms, with no real words: it was "mm-hm" or a cough, so he carries on
LONGEST_HOLD = 1.5          # seconds: real words arrive sooner than this, so a hum, a telly or a lost line can't keep him silent
NO_HOLD_FOR = 3             # seconds after a hold that had no words in it: a telly with gaps can't stop him over and over
LONGEST_TURN = 20           # seconds of "still talking" before we stop believing it
# Seconds of nobody talking, counted from the end of his last word: a soft check-in, a harder one, then goodbye (as Ovela does).
CHECK_IN, LAST_CHECK, HANG_UP = 20, 25, 40
HOLD_ON = 90                # before the first check-in, for someone who said "hang on" or "let me write it down"
CLOSING = 20                # seconds before the end: a quiet line gets a turn here, so the last character's goodbye fits

LISTENING_NOISES = set("mm mmm hmm hm mhm mmhm mhmm mmhmm uh uhhuh um ah oh yeah yep yup yes ya ok okay right sure alright "
                       "good great cool nice fine thanks gotcha ahh ohh aha cheers sweet lovely perfect awesome ta".split())


@dataclass(frozen=True)
class Line:
    text: str
    speed: float | None = None      # None is the character's usual speed
    volume: float = 1.0             # 2 is about 6 dB louder
    keep_going: bool = False        # the caller can't stop this one
    emotion: str | None = None      # one of Cartesia's, or None for the voice as it is
    away: bool = False              # said to somebody else, with his mouth turned from the phone
    pieces: tuple = ()              # said a piece at a time, `gap` seconds of quiet between, for a "yep"; their words make `text`
    gap: float = 0.0


class Played(NamedTuple):
    line: Line
    heard: str                      # its words that reached the phone
    unheard: str                    # the rest of it, which never did


def wants_the_floor(words):
    """Real words, not "mm-hm". A first guess of one or two letters isn't trusted: Deepgram often corrects it."""
    words = re.sub(r"\b(i see|got it|of course|thank you|uh huh|mm hmm)\b", "", words.lower().replace("-", ""))
    return any(w not in LISTENING_NOISES and (len(w) > 2 or w in ("no", "eh")) for w in re.findall(r"[a-z0-9']+", words))


class Call:
    def __init__(self, stream, messages, send, ears, voice, cast, noise, limit=300, silence=(CHECK_IN, LAST_CHECK, HANG_UP), think=6):
        self._stream, self._messages, self._send = stream, messages, send
        self._ears, self._voice, self._cast, self._mixer = ears, voice, cast, Mixer(noise, cast[0].noise)
        self._limit, self._silence, self._think = limit, silence, think
        self._turns = asyncio.Queue()
        self._reply, self._who, self._cut, self._cut_next = None, cast[0], False, False
        self._words, self._queued_ms, self._starts = [], 0, []  # _starts: where each line begins, and whether it can be stopped
        self._out = []                                          # the lines of this reply that have begun going out
        self._caller_since = None                               # when they started talking, if they still are
        self._came_on = 0                                       # when the character they're talking to came on
        self._detector = VoiceDetector()
        self._held, self._no_hold_until = None, 0               # when he held his tongue, and how long not to again
        self._began = time.monotonic()
        for who in cast:
            if hasattr(who, "ends_at"):
                who.ends_at = self._began + limit
        self.events = []                                        # (seconds into the call, what happened, words)

    async def run(self):
        """Plays the whole call. Returns "done", "hung up", "time up" or "failed"."""
        sound = asyncio.create_task(self._send_sound())
        caller = asyncio.create_task(self._take_sound())
        play = asyncio.create_task(self._play())
        tasks = [sound, caller, play]
        try:
            await asyncio.wait(tasks, timeout=self._limit, return_when=asyncio.FIRST_COMPLETED)
            if play.done():
                if play.exception():
                    log.error("call failed: %s", type(play.exception()).__name__)
                    return "failed"
                return play.result()
            if caller.done() and isinstance(caller.exception(), OverBudget):
                return "failed"
            return "hung up" if sound.done() or caller.done() else "time up"
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.gather(self._ears.close(), self._voice.close(), return_exceptions=True)

    def _note(self, what, words=""):
        self.events.append((round(time.monotonic() - self._began, 3), what, words))

    # What the caller hears

    async def _send_sound(self):
        loop = asyncio.get_running_loop()
        due, was_talking = loop.time(), False
        while True:
            if self._held and not self._cut and time.monotonic() - self._held > LONGEST_HOLD:
                self._carry_on()
            if self._cut_next:
                self._cut_him_off()
            talking = self._mixer.talking and not self._mixer.paused
            if talking and not was_talking:
                self._note("voice starts")
            was_talking = talking
            await asyncio.wait_for(self._send(json.dumps({"event": "media", "streamSid": self._stream, "media": {
                "payload": base64.b64encode(self._mixer.next_frame()).decode()}})), 2)
            due += TICK
            if loop.time() - due > 0.2:
                due = loop.time()                               # a long stall: carry on from now, don't send a burst
            await asyncio.sleep(max(0, due - loop.time()))

    # What the caller does

    async def _take_sound(self):
        async for message in self._messages:
            try:
                m = json.loads(message)
                if m["event"] == "stop":
                    return
                if m["event"] != "media":
                    continue
                sound = base64.b64decode(m["media"]["payload"])
            except (ValueError, TypeError, KeyError, binascii.Error):
                continue
            self._listen_for_a_voice(sound)
            await self._ears.hear(sound)

    def _listen_for_a_voice(self, sound):
        self._detector.hear(sound)
        if self._held:
            if self._detector.quiet_for >= LET_GO_AFTER or not self._can_be_stopped():
                self._carry_on()
        elif self._detector.sure and self._mixer.talking and self._can_be_stopped() and time.monotonic() > self._no_hold_until:
            self._mixer.paused, self._held = True, time.monotonic()         # hold now; the words decide whether he stops for good
            self._note("holds")

    def _carry_on(self):
        self._mixer.paused, self._held, self._no_hold_until = False, None, time.monotonic() + NO_HOLD_FOR
        self._note("carries on")

    async def _take_words(self):
        try:
            async for event, words in self._ears.events():
                if event in ("StartOfTurn", "Update"):
                    self._caller_is_talking(words)
                elif event == "Reconnected":
                    self._caller_since = None
                elif event == "EndOfTurn":
                    began, self._caller_since = self._caller_since, None
                    if self._for_someone_else(began):
                        continue
                    if self._can_be_stopped() and self._queued_ms and not wants_the_floor(words):
                        if self._held:
                            self._carry_on()
                    elif words.strip():
                        self._cut_him_off()
                        self._note("caller", words)
                        self._turns.put_nowait(words)
        except Exception as e:                                  # nobody awaits this task, so _play has to be told
            self._turns.put_nowait(e)

    def _caller_is_talking(self, words):
        if not words:
            return
        self._caller_since = self._caller_since or time.monotonic()
        if self._for_someone_else(self._caller_since):
            return
        if wants_the_floor(words):
            self._cut_him_off()
            if not self._replying():
                line = self._who.cut_in(time.monotonic() - self._caller_since)
                if line:
                    self._caller_since = time.monotonic()       # the next one has to be earned again
                    self._turns.put_nowait(line)

    def _for_someone_else(self, began):
        """A turn begun before this character came on was meant for the last one, however late Deepgram ends it."""
        return began is not None and began < self._came_on

    def _replying(self):
        return self._reply is not None and not self._reply.done()

    def _can_be_stopped(self):
        """What counts is the line they're hearing, not the one being made."""
        playing = [can for starts, can in self._starts if starts <= self._mixer.sent_ms]
        return self._replying() and (not playing or playing[-1])

    def _cut_him_off(self):
        if self._replying() and not self._can_be_stopped():
            self._cut_next = True                               # as soon as the line nobody can stop is over
        elif self._replying() and not self._cut:
            self._cut, self._held = True, None
            self._mixer.paused = True                           # nothing more goes out from this moment
            self._reply.cancel()

    # The characters

    async def _play(self):
        await self._voice.connect()
        ears = asyncio.create_task(self._hear_from_the_start())
        try:
            for self._who in self._cast:
                self._mixer.noise_level = self._who.noise
                self._forget_what_was_for_someone_else()
                self._came_on = time.monotonic()
                await self._say(self._who.opening())
                silences, unanswered = 0, ""
                while not self._who.over:
                    turn = await self._next_turn(self._quiet_for(silences))
                    if isinstance(turn, Exception):
                        await self._say([self._who.deaf()])
                        raise turn
                    if isinstance(turn, Line):
                        await self._say([turn])
                        continue
                    if turn is None:
                        silences += 1
                        await self._say(self._who.silence(silences))
                        if self._who.over:                      # nobody's there, so there's nobody to pass on
                            return "done"
                        continue
                    silences, turn = 0, f"{unanswered} {turn}".strip()
                    said_something = await self._say(self._who.answer(turn))
                    unanswered = "" if said_something else turn
                    from line.help import GO                    # here, not at the top: help.py imports Line from this file
                    if any(line is GO for line in self._out):  # they're ringing for help: nobody else comes on
                        await asyncio.sleep(0.3)
                        return "done"
            await asyncio.sleep(0.3)                            # let the last word reach the phone
            return "done"
        finally:
            ears.cancel()
            await asyncio.gather(ears, return_exceptions=True)

    def _forget_what_was_for_someone_else(self):
        waiting = [self._turns.get_nowait() for _ in range(self._turns.qsize())]
        for turn in waiting:
            if isinstance(turn, Exception):
                self._turns.put_nowait(turn)

    async def _hear_from_the_start(self):
        try:
            await self._ears.connect()
        except Exception as e:
            self._turns.put_nowait(e)
            return
        await self._take_words()

    def _quiet_for(self, silences):
        """How long to wait for them now: each check-in comes at its own second, counted from his last real line,
        and one comes just inside the last CLOSING seconds, so there's a turn left for a goodbye."""
        quiet = self._silence[0] + getattr(self._who, "wait_longer", 0) if silences == 0 else \
            self._silence[min(silences, 2)] - self._silence[min(silences, 2) - 1]
        left = self._began + self._limit - time.monotonic()
        return min(quiet, left - CLOSING + 0.05) if left > CLOSING else quiet

    async def _next_turn(self, patience):
        """What the caller said, a Line to talk over them with, an error, or None if nobody spoke."""
        while True:
            try:
                turn = await asyncio.wait_for(self._turns.get(), patience)
            except TimeoutError:
                if self._caller_since and time.monotonic() - self._caller_since < LONGEST_TURN:
                    continue
                self._caller_since = None
                return None
            while isinstance(turn, str) and not self._turns.empty():
                more = self._turns.get_nowait()
                if not isinstance(more, str):
                    if isinstance(more, Exception):
                        return more
                    continue                                    # too late to talk over them: they've finished
                turn = f"{turn} {more}"
            if isinstance(turn, Line) and self._caller_since is None:
                continue
            return turn

    async def _say(self, lines, covering=False):
        """Says the lines, tells the character what had gone out, and returns that. One failure is covered, two end the call."""
        self._mixer.stop_talking()
        self._words, self._queued_ms, self._starts, self._cut, self._cut_next, self._held = [], 0, [], False, False, None
        self._out = []
        if isinstance(lines, list) and lines:                  # known now, so a line nobody can stop can't be stopped before it begins
            self._starts.append((0, not lines[0].keep_going))
        self._reply = asyncio.create_task(self._say_lines(lines))
        try:
            await asyncio.wait([self._reply])
        finally:
            self._reply.cancel()                                # only matters when the whole call is ending
        sent = self._mixer.stop_talking()
        cut = self._reply.cancelled()
        failure = None if cut else self._reply.exception()
        text = " ".join(w for w, end, _ in self._words if end <= sent) if cut or failure else self._reply.result()
        if cut or text:
            self._note("cut off after" if cut else "said", text)
        self._who.heard(text, bool(cut or failure), self._played(sent if cut or failure else None))
        if failure:
            log.warning("reply failed: %s", type(failure).__name__)
            if covering:
                raise failure
            return await self._say([self._who.trouble()], covering=True) or text
        return text

    def _played(self, sent):
        """Each line that began going out, with what of it reached the phone. `sent` None: all of it did."""
        out = []
        for i, line in enumerate(self._out):
            heard = line.text if sent is None else " ".join(w for w, end, n in self._words if n == i and end <= sent)
            out.append(Played(line, heard, " ".join(line.text.split()[len(heard.split()):])))
        return out

    async def _say_lines(self, lines):
        said = []
        async with aclosing(_one_by_one(lines)) as lines:
            while True:
                try:
                    line = await asyncio.wait_for(anext(lines), self._think)
                except StopAsyncIteration:
                    break
                self._starts.append((self._queued_ms, not line.keep_going))
                self._out.append(line)
                await self._say_line(line)
                said.append(line.text)
        while self._mixer.talking:
            await asyncio.sleep(TICK)
        return " ".join(said)

    async def _say_line(self, line):
        speed, level, n = line.speed or self._who.speed, Leveller(line.volume, line.away), len(self._out) - 1
        for i, piece in enumerate(line.pieces or (line.text,)):
            if i:                                               # quiet under the noise: the call can still stop or hold him here
                self._mixer.say(bytes(int(line.gap * RATE) * 2))
                self._queued_ms += line.gap * 1000
            starts = self._queued_ms
            async with aclosing(self._voice.say(piece, self._who.voice, speed, line.emotion)) as sound:
                async for got in sound:
                    if isinstance(got, bytes):
                        self._mixer.say(level(got))
                        self._queued_ms += len(got) / 16
                    else:
                        self._words += [(word, starts + end * 1000, n) for word, end in got]


async def _one_by_one(lines):
    if isinstance(lines, list):
        for line in lines:
            yield line
    else:
        async with aclosing(lines):
            async for line in lines:
                yield line
