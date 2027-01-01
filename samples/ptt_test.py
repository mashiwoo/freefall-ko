
import asyncio, time, wave, sys
from freefall.audio.ko_voice import PttSegmenter, run_ptt, load, HOOK, configure_hook, apply_vad
from freefall.audio.vad import EnergyVAD
from freefall.audio.sources import read_wav
from freefall.audio.local_speech import LocalTranscription
from freefall.audio.voice import VoicePipeline
from freefall.config import load_config

def say(*a): print(*a, flush=True)

RATE = 16000
CH = int(RATE * 0.03) * 2

def chunks_of(pcm):
    return [pcm[i:i+CH] for i in range(0, len(pcm), CH)]

say("settings", load())

# --- 1. segmenter: press at chunk 10, release at chunk 10+len
pcm, rate = read_wav(r"C:\AI-agents\freefall\samples\ko1.wav")
assert rate == RATE
speech = chunks_of(pcm)
silence = bytes(CH)
seq = [silence]*10 + speech + [silence]*5
press_at, release_at = 10, 10 + len(speech)
seg = PttSegmenter(rate=RATE, max_s=15)
outs = []
t = 0.0
for i, c in enumerate(seq):
    down = press_at <= i < release_at
    r = seg.feed(c + bytes(CH - len(c)), down, now=t)
    if r is not None:
        outs.append((i, r))
    t += 0.03
say("SEGMENT release_chunk", release_at, "finished_at", [i for i,_ in outs], "segments", len(outs),
    "audio_s", round(len(outs[0][1])/2/RATE, 2) if outs else None, "speech_s", round(len(pcm)/2/RATE, 2))

# short tap dropped
seg = PttSegmenter(rate=RATE)
res = []
for i in range(20):
    r = seg.feed(silence, i in (5, 6), now=i*0.03)
    if r is not None: res.append(r)
say("SHORT_TAP segments", len(res))

# max cap
seg = PttSegmenter(rate=RATE, max_s=2.0)
res = []
for i in range(200):
    r = seg.feed(silence, 10 <= i < 190, now=i*0.03)
    if r is not None: res.append((i, round(len(r)/2/RATE,2)))
say("MAX_CAP", res)

# --- 2. VAD noise gate settings
v = EnergyVAD(rate=RATE)
before = (v.min_db, v.margin_db, v.start_ms, v.max_utterance_s)
apply_vad(v, load())
say("VAD before", before, "after", (v.min_db, v.margin_db, v.start_ms, v.max_utterance_s))

# steady noise at -35 dBFS: old defaults vs new
import math, array
def noise(db, n=CH//2):
    amp = int(32768 * 10 ** (db/20) * math.sqrt(2))
    a = array.array("h", [amp if k % 2 == 0 else -amp for k in range(n)])
    return a.tobytes()
for label, cfg in (("old", None), ("new", load())):
    vv = EnergyVAD(rate=RATE)
    if cfg: apply_vad(vv, cfg)
    starts = 0
    for i in range(300):
        c = noise(-60) if i < 50 else noise(-35)
        starts += sum(1 for e in vv.feed(c) if e.kind == "start")
    say("NOISE_-35dB", label, "starts", starts)

# --- 3. interrupt monitor ignores PTT key
from freefall.safety.killswitch import KillSwitch
from freefall.act.interrupt import UserInputMonitor
configure_hook(load())
say("HOOK", HOOK)
seen = []
m = UserInputMonitor(KillSwitch(), on_user_input=lambda k, c, t: seen.append((k, c)))
m.handle("key_down", 0x78, False)
m.handle("key_down", 0x41, False)
m.handle("mouse_move", None, False)
say("MONITOR events", seen, "count", m.user_events)

# --- 4. full PTT path with whisper, simulated key
class P:
    pass

async def main():
    cfg = load_config()
    stt = LocalTranscription(cfg.stt, cfg.stt_language)
    t0 = time.perf_counter()
    await stt.warm()
    say("WARM", round(time.perf_counter()-t0, 2))
    lines = []
    logged = []
    finals = []
    pipe = VoicePipeline(stt, None, on_intent=lambda x: finals.append(("intent", x)), on_final=lambda x: finals.append(("final", x)))
    state = {"down": False}
    async def source():
        for i, c in enumerate(seq):
            state["down"] = press_at <= i < release_at
            yield c + bytes(CH - len(c)), RATE
            await asyncio.sleep(0)
        for i in range(5):
            state["down"] = False
            yield silence, RATE
    s = load()
    t0 = time.perf_counter()
    await run_ptt(pipe, source(), s, lambda m: lines.append(m), log=lambda t, **f: logged.append((t, f)), key_state=lambda: state["down"])
    for l in lines: say("  OUT", l)
    say("CALLBACKS", finals)
    say("LOG", logged)
    say("EVENTS", [(e.kind, e.text) for e in pipe.events])

asyncio.run(main())
