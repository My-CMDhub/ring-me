"""The web door. Twilio rings /voice, the call's sound runs over /media, and /after is what the caller hears when it ends.
GET / is a page that rings Dave from the browser: POST /token gives it a short pass, and Twilio then rings /voice like a phone call.

Run it with one worker: the one-time tokens live in memory.
    uvicorn --factory line.app:create_app --workers 1
"""
import asyncio
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Connect, VoiceResponse

from line.call import Call, Line
from line.dave import Dave, Model
from line.ears import URL as EARS_URL
from line.ears import Ears
from line.free_dave import FreeDave
from line.free_maya import FreeMaya
from line.job import make_job
from line.maya import Maya
from line.memory import BROWSER, BROWSERS_A_DAY, Memory
from line.mixer import SITES, site_noise
from line.spend import LIMIT, Meter, OverBudget
from line.voice import URL as VOICE_URL
from line.voice import Voice

log = logging.getLogger(__name__)
TOKEN_LASTS = 60            # seconds between the webhook and the socket; Twilio takes about one

A_CALL_COSTS = 0.25         # US dollars, at most: below this we don't start one
RESERVE = 2 * A_CALL_COSTS  # counted as spent while a call is on, so a crash in the middle of one can't lose its cost
BIGGEST_REQUEST = 64_000    # bytes; Twilio's are about one thousand

TOO_MANY = "Dave's had enough phone calls for one day. Ring him again tomorrow."
NO_MORE_BROWSERS = "Dave's taken all his calls from the web for today. You can still ring him on the phone number on the Ring Me page."
CLOSED = "Dave's phone is off at the moment. Please try again another day."
SORRY = "Sorry, the line dropped out. Please ring again."
TIME_UP = "That's all the time we have on this call. Ring again whenever you like."
PAUSED = "Calls from the browser are paused at the moment. Please try again another day."
NOT_SET_UP = "Calls from the browser are not set up yet."
WEB = Path(__file__).parent / "web"
PASS_LASTS = 600            # seconds a browser's token is good for: long enough to ring, and a call ends within 5 minutes


class Notice(Maya):
    """The first words of every call, in Maya's voice. Nobody can talk over them.

    An iPhone screening an unknown caller shows the first sentence, so a call we make says who it is first.
    """
    PREMISE = "Your tap's leaking: catch the day, time, price, his mobile number and what he needs you to do."
    PROMISES = "Dave and Maya are AI characters; we keep some of your words, never the sound."
    WORDS = f"This is a practice call. {PREMISE} {PROMISES} Putting you through."
    RINGING = f"Hi, it's Ring Me, the phone-call practice line, ringing for your practice call with Dave the plumber. {PREMISE} {PROMISES}"

    def __init__(self, job, rang_them=False):
        super().__init__(job)
        self.words = self.RINGING if rang_them else self.WORDS

    def opening(self):
        return [Line(self.words, keep_going=True)]

    def trouble(self):
        return self.opening()[0]                # a broken voice doesn't get them past it: they hear it all, or the call ends

    def heard(self, text, cut, played=None):
        self.over = not cut


def make_cast(job, model, level, before, rang_them=False, mode=None, maya_mode=None, past=None):
    """By default the model runs Dave's side of the call from code's card (line/free_dave.py). `mode` "scripted" is the old Dave.
    Maya is the same (line/free_maya.py): `maya_mode` "scripted" is the old one."""
    # `past` is what each of this caller's calls picked (line/memory.py), so Dave's day this call isn't the last one's.
    dave = (Dave if mode == "scripted" else FreeDave)(job, model, level, before, rang_them=rang_them, past=past)
    maya = Maya(job) if maya_mode == "scripted" else FreeMaya(job, model)
    if isinstance(maya, FreeMaya) and isinstance(dave, FreeDave):
        dave.maya = maya                                        # a day they asked him for, she passes on too
    return [Notice(job, rang_them), dave, maya]


def create_app(env=None, data="data", model=None, ears_url=EARS_URL, voice_url=VOICE_URL):
    if env is None:
        load_dotenv(".env")
        env = os.environ
    meter = Meter(Path(data) / "spend.json", float(env.get("SPEND_LIMIT_USD") or LIMIT))
    memory = Memory(env.get("DATABASE_URL") or Path(data) / "calls.db", env["CALLER_HASH_SECRET"],
                    level=int(env["STUDY_LEVEL"]) if env.get("STUDY_LEVEL") else None,
                    browsers=int(env.get("BROWSER_CALLS_A_DAY") or BROWSERS_A_DAY))
    try:
        meter.at_least(memory.spent())
    except OverBudget:
        log.error("the spend count is damaged: calls will be turned away")
    model = model or Model(env["OPENAI_API_KEY"], meter, name=env.get("MODEL_NAME"))
    public, auth, noise = (env.get("PUBLIC_URL") or "").rstrip("/"), env.get("TWILIO_AUTH_TOKEN"), [site_noise(**site) for site in SITES]
    waiting, ended, answered = {}, {}, set()       # token -> (call id, when, who rang, did we ring them); call id -> how it ended; call ids
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, max_body_size=BIGGEST_REQUEST)
    app.state.clock, app.state.hello_within = time.monotonic, 5
    ours = {n for n in (env.get("RING_FROM"), env.get("TWILIO_PHONE_NUMBER")) if n}     # numbers we ring testers from
    keys = [env.get(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_API_KEY_SID", "TWILIO_API_KEY_SECRET", "TWIML_APP_SID")]
    browsers_off = PAUSED if (env.get("BROWSER_CALLS") or "").lower() == "off" else None if all(keys) else NOT_SET_UP

    live, one_at_a_time = set(), threading.Lock()

    def save_spent():
        """The meter itself stays on this disk: it's read many times a second in a call, and a slow database would freeze Dave."""
        with one_at_a_time:
            memory.save_spent(meter.total + RESERVE * len(live))

    async def from_twilio(request):
        form = dict(await request.form())
        signature = request.headers.get("X-Twilio-Signature", "")
        if not auth or not public or not RequestValidator(auth).validate(public + request.url.path, form, signature):
            raise HTTPException(403)
        return form

    def say(words=None):
        answer = VoiceResponse()
        if words:
            answer.say(words, language="en-AU")
        answer.hangup()
        return Response(str(answer), media_type="application/xml")

    @app.get("/health")
    async def health():
        return {"ok": True, "model": getattr(model, "health", "ok")}

    @app.post("/voice")
    async def voice(request: Request):
        form = await from_twilio(request)
        if form.get("CallSid") in answered:         # each call is answered once, so a copied request buys nothing
            return say(SORRY)
        if not meter.can_pay(A_CALL_COSTS):
            log.error("the spend limit is reached: calls are being turned away")
            return say(CLOSED)
        if browsers_off and form.get("From", "").startswith("client:"):
            return say(CLOSED)                      # switched off after the page gave them a token
        answered.add(form.get("CallSid"))
        # When we ring a tester, the tester is the one being called. Only a call from our own number is ours: a browser's
        # device.connect() params arrive as form fields, so its To and Direction can say anything.
        caller = form.get("From", "")
        rang_them = caller in ours and not caller.startswith("client:") and form.get("Direction", "").startswith("outbound")
        if rang_them:
            caller = form.get("To", "")
        try:
            begun = await asyncio.to_thread(memory.begin, caller)
        except Exception as e:                      # only its type: the message can hold the database's address
            log.error("the database failed: %s", type(e).__name__)
            return say(SORRY)
        if not begun:
            return say(TOO_MANY)
        now, token = app.state.clock(), secrets.token_urlsafe(24)
        for old in [t for t, (_, when, *_) in waiting.items() if now - when > TOKEN_LASTS]:
            del waiting[old]
        waiting[token] = form.get("CallSid"), now, begun, rang_them
        answer, connect = VoiceResponse(), Connect(action="/after")
        connect.stream(url=public.replace("https://", "wss://", 1) + "/media").parameter(name="token", value=token)
        answer.append(connect)
        return Response(str(answer), media_type="application/xml")

    @app.get("/")
    async def page():
        html = (WEB / "try.html").read_text()
        return HTMLResponse(html.replace("DISABLED", "disabled" if browsers_off else "").replace("<!--why-->", browsers_off or ""))

    @app.get("/twilio.min.js")
    async def sdk():
        return FileResponse(WEB / "twilio.min.js", media_type="text/javascript", headers={"Cache-Control": "public, max-age=86400"})

    @app.post("/token")
    async def token(request: Request):
        """A pass for one browser to ring our TwiML App, named by the random id it keeps. The limits are counted again when it rings."""
        def no(status, why):
            return JSONResponse({"error": why}, status)
        if browsers_off:
            return no(503, browsers_off)
        try:
            id = (await request.json())["id"]
        except (ValueError, KeyError, TypeError):
            id = None
        if not isinstance(id, str) or not BROWSER.fullmatch("client:" + id):
            return no(400, "Please reload the page and try again.")
        if not meter.can_pay(A_CALL_COSTS):
            return no(503, CLOSED)
        try:
            room = await asyncio.to_thread(memory.can_begin, "client:" + id)
        except Exception as e:
            log.error("the database failed: %s", type(e).__name__)
            return no(503, SORRY)
        if not room:
            return no(429, NO_MORE_BROWSERS)
        account, key, secret, app_sid = keys
        token = AccessToken(account, key, secret, identity=id, ttl=PASS_LASTS)
        token.add_grant(VoiceGrant(outgoing_application_sid=app_sid))
        return JSONResponse({"token": token.to_jwt()}, headers={"Cache-Control": "no-store"})

    @app.post("/after")
    async def after(request: Request):
        form = await from_twilio(request)
        outcome = ended.pop(form.get("CallSid"), "failed")
        return say({"failed": SORRY, "time up": TIME_UP}.get(outcome))

    async def who_is_this(socket):
        """(stream id, call id, who rang, did we ring them) if Twilio's hello carries a fresh token for this very call, else None."""
        try:
            async with asyncio.timeout(app.state.hello_within):
                m = {}
                while m.get("event") != "start":
                    m = json.loads(await socket.receive_text())
            start = m["start"]
            sid, when, begun, rang_them = waiting.pop(start["customParameters"]["token"])
        except (TimeoutError, WebSocketDisconnect, ValueError, KeyError, TypeError, AttributeError):
            return None
        if sid != start.get("callSid") or app.state.clock() - when > TOKEN_LASTS:
            return None
        return m["streamSid"], sid, begun, rang_them

    @app.websocket("/media")
    async def media(socket: WebSocket):
        await socket.accept()
        caller = await who_is_this(socket)
        if not caller:
            await socket.close(1008)
            return
        stream, sid, begun, rang_them = caller
        live.add(sid)
        try:
            await asyncio.to_thread(save_spent)
        except Exception as e:
            log.error("the database failed, so this call can't be counted: %s", type(e).__name__)
            live.discard(sid)
            await socket.close(1011)
            return
        cast = make_cast(make_job(begun.seed, begun.past), model, begun.level, begun.before, rang_them, env.get("DAVE_MODE"), env.get("MAYA_MODE"),
                         past=begun.past)
        call = Call(stream, socket.iter_text(), socket.send_text, Ears(env["DEEPGRAM_API_KEY"], meter, ears_url),
                    Voice(env["CARTESIA_API_KEY"], meter, voice_url), cast, noise[cast[1].site])
        warming = asyncio.create_task(model.warm()) if isinstance(model, Model) else None
        outcome = "failed"
        try:
            outcome = await call.run()
        finally:
            if warming:
                warming.cancel()
            if outcome != "hung up":
                ended[sid] = outcome
            maya = cast[-1]
            live.discard(sid)
            failures = sum(getattr(who, "model_failures", 0) for who in cast)       # a count, never words
            if failures:
                log.warning("call %s: %d model requests failed", begun.id, failures)
            for keep in (lambda: memory.finish(begun, outcome, maya.marks, maya.answers,
                                                   [e for e in call.events if e[2] and e[1] in ("caller", "said", "cut off after") or e[1] == "voice starts"],
                                                   {**cast[1].picks, "model_failures": failures}), save_spent):
                try:
                    await asyncio.to_thread(keep)
                except Exception as e:
                    log.error("the database failed after a call: %s", type(e).__name__)
            log.info("call %s: %s, level %s, caught %s", begun.id, outcome, begun.level, maya.caught)
            try:
                await socket.close()
            except (RuntimeError, WebSocketDisconnect):
                pass                                # they'd already gone

    return app
