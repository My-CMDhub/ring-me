"""The caller's side of the call: phone audio goes to Deepgram Flux, and what they said comes back in turns."""
import asyncio
import json
import logging
from urllib.parse import quote

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidHandshake, WebSocketException

from line.job import STREETS
from line.spend import speech_cost

log = logging.getLogger(__name__)
# mip_opt_out: the caller's voice isn't kept to train models. 1.5 s is long enough to think in a second language.
URL = ("wss://api.deepgram.com/v2/listen?model=flux-general-en&encoding=mulaw&sample_rate=8000"
       "&eot_threshold=0.7&eot_timeout_ms=1500&mip_opt_out=true"
       # Every street Dave might name, never only the right one: without this "Kurrajong" came back as "Curzon".
       + "".join(f"&keyterm={quote(s)}" for s in STREETS))
PIECE = 640                 # 80 ms, the size Deepgram asks for
MINUTE = 60
DROPS_ALLOWED = 3


class EarsLost(Exception):
    """Deepgram is gone and one more try didn't bring it back."""


class Ears:
    def __init__(self, key, meter, url=URL):
        self._key, self.meter, self._url = key, meter, url if "?" in url else url + "?" + URL.split("?")[1]
        self._ws, self._waiting, self._heard, self._paid, self._closing = None, b"", 0, 0, False

    async def connect(self):
        self._pay()
        await self._open()

    def _pay(self):
        while self._heard / 8000 >= self._paid:
            self.meter.charge("speech", speech_cost(MINUTE))
            self._paid += MINUTE

    async def _open(self):
        try:
            self._ws = await connect(self._url, additional_headers={"Authorization": f"Token {self._key}"},
                                     open_timeout=3, close_timeout=1, ping_interval=5, ping_timeout=5)
        except (OSError, TimeoutError, InvalidHandshake) as e:
            raise EarsLost(type(e).__name__) from None

    async def hear(self, ulaw):
        if not self._ws:
            return
        self._waiting += ulaw
        self._heard += len(ulaw)
        self._pay()
        if len(self._waiting) < PIECE:
            return
        piece, self._waiting = self._waiting, b""
        try:
            await asyncio.wait_for(self._ws.send(piece), 1)
        except (WebSocketException, TimeoutError):
            pass                            # events() notices the same drop and reconnects

    async def events(self):
        """(event, words so far): StartOfTurn, Update and EndOfTurn, or Reconnected when a turn may have been lost."""
        for drops in range(DROPS_ALLOWED + 1):
            if drops:
                await self._ws.close()                          # after an Error message it's still open
                await self._open()
                yield "Reconnected", ""
            try:
                async for message in self._ws:
                    m = json.loads(message)
                    if m["type"] == "TurnInfo":
                        yield m["event"], m["transcript"]
                    elif m["type"] == "Error":
                        log.warning("deepgram error %s", m.get("code"))
                        break
            except WebSocketException:
                pass
            if self._closing:
                return
            log.warning("deepgram connection dropped")
        raise EarsLost("kept dropping")

    async def close(self):
        self._closing = True
        self.meter.refund("speech", speech_cost(self._paid - self._heard / 8000))
        self._paid = self._heard / 8000
        if self._ws:
            try:
                await asyncio.wait_for(self._ws.send('{"type": "CloseStream"}'), 1)
            except (WebSocketException, TimeoutError):
                pass
            await self._ws.close()
