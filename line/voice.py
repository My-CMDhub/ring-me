"""Dave's and Maya's voices: one sentence goes to Cartesia, and 8 kHz sound comes back with the time each word ends."""
import asyncio
import base64
import json
import logging
from itertools import count

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidHandshake, WebSocketException
from websockets.protocol import State

from line.spend import voice_cost

log = logging.getLogger(__name__)
URL = "wss://api.cartesia.ai/tts/websocket"
VERSION = "2025-04-16"


class VoiceLost(Exception):
    """This sentence can't be finished. The next one may still work."""


class Voice:
    """Says one sentence at a time. `patience` is how long to wait for the next piece of sound, in seconds."""
    def __init__(self, key, meter, url=URL, patience=3.0):
        self._key, self.meter, self._url, self._patience = key, meter, url, patience
        self._ws, self._ids = None, count(1)

    async def connect(self):
        if self._ws and self._ws.state is State.OPEN:
            return
        try:
            self._ws = await connect(self._url, additional_headers={"X-API-Key": self._key, "Cartesia-Version": VERSION},
                                     open_timeout=3, close_timeout=1, ping_interval=5, ping_timeout=5)
        except (OSError, TimeoutError, InvalidHandshake) as e:
            raise VoiceLost(type(e).__name__) from None

    async def say(self, text, voice, speed=1.0, emotion=None):
        """Yields sound as bytes, and word times as a list of (word, second it ends)."""
        for last_try in (False, True):
            self.meter.charge("voice", voice_cost(text))
            started = False
            try:
                async for got in self._say_once(text, voice, speed, emotion):
                    started = started or isinstance(got, bytes)
                    yield got
                return
            except (VoiceLost, WebSocketException, TimeoutError) as e:
                log.warning("cartesia trouble: %s", type(e).__name__)
                if self._ws and not isinstance(e, VoiceLost):
                    self._ws.transport.abort()  # it went quiet or broke, so the next try gets a fresh connection
                    self._ws = None
                if started or last_try:         # saying it again from the start would repeat what they heard
                    raise VoiceLost("no more sound") from None

    async def _say_once(self, text, voice, speed, emotion):
        await self.connect()
        context = str(next(self._ids))
        finished = False
        await self._ws.send(json.dumps({
            "context_id": context, "model_id": "sonic-3", "transcript": text, "voice": {"mode": "id", "id": voice},
            "language": "en", "add_timestamps": True, "continue": False,
            "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": 8000},
            "generation_config": {"speed": speed} | ({"emotion": emotion} if emotion else {})}))
        try:
            while True:
                m = json.loads(await asyncio.wait_for(self._ws.recv(), self._patience))
                if m.get("context_id") != context:
                    continue                    # the tail of a sentence the caller cut off
                if m["type"] == "chunk":
                    yield base64.b64decode(m["data"])
                elif m["type"] == "timestamps":
                    w = m["word_timestamps"]
                    yield list(zip(w["words"], w["end"]))
                elif m["type"] == "done":
                    finished = True
                    return
                elif m["type"] == "error":
                    finished = True
                    raise VoiceLost(str(m.get("status_code")))
        finally:
            if not finished:
                try:
                    await asyncio.wait_for(self._ws.send(json.dumps({"context_id": context, "cancel": True})), 1)
                except (WebSocketException, TimeoutError):
                    pass

    async def close(self):
        if self._ws:
            await self._ws.close()
