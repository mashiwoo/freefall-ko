import asyncio, io, sys, time, json
from freefall.config import load_config
from freefall.decide import get_decider
from freefall.decide import base as dq
from freefall.providers import get_provider
from freefall.providers import openai_compatible as oc
from freefall.types import Frame, Message
from freefall.brain.prompt import system_prompt
from freefall.commands import parse_all
from freefall.audio.voice import INTENT_COMPLETE

def say(*a):
    print(*a, flush=True)

cfg = load_config()
mode = sys.argv[1]
if mode in ("default", "planner-default"):
    cfg.reasoning_effort = ""
elif mode in ("fixed", "planner-fixed"):
    cfg.reasoning_effort = "none"

stats = {}
original = oc.sse_json
async def wrapped(*args, **kw):
    p = kw.get("payload", {})
    stats["request"] = {k: p.get(k) for k in ("model", "max_tokens", "reasoning_effort", "chat_template_kwargs") if k in p}
    async for ev in original(*args, **kw):
        for ch in ev.get("choices") or []:
            d = ch.get("delta") or {}
            for k in ("reasoning", "reasoning_content"):
                if d.get(k):
                    stats["reasoning_chars"] = stats.get("reasoning_chars", 0) + len(d[k])
            if d.get("content"):
                stats["content"] = stats.get("content", "") + d["content"]
            if ch.get("finish_reason"):
                stats["finish"] = ch["finish_reason"]
        if ev.get("usage"):
            stats["usage"] = {k: ev["usage"].get(k) for k in ("prompt_tokens", "completion_tokens")}
        yield ev
oc.sse_json = wrapped

async def timed(label, factory, limit):
    global stats
    stats = {}
    t0 = time.perf_counter()
    try:
        async with asyncio.timeout(limit):
            r = await factory()
        if isinstance(r, list) and r and hasattr(r[0], "probability"):
            r = [{"name": x.name, "probability": x.probability} for x in r]
        say(label, "OK", f"{time.perf_counter()-t0:.2f}s", r)
    except Exception as e:
        say(label, "ERR", f"{time.perf_counter()-t0:.2f}s", type(e).__name__, str(e)[:300])
    s = dict(stats)
    if "content" in s:
        s["content"] = s["content"][:500]
    say("   stream:", json.dumps(s, ensure_ascii=False))

async def planner():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1280, 720), (30, 70, 110))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 670, 1280, 720), fill=(235, 235, 235))
    d.rectangle((560, 680, 640, 712), fill=(210, 210, 210))
    d.text((575, 690), "Start", fill=(0, 0, 0))
    # simple desktop icon for Notepad
    d.rectangle((60, 60, 124, 124), fill=(250, 250, 250), outline=(20, 20, 20))
    for y in range(72, 116, 10):
        d.line((70, y, 114, y), fill=(40, 90, 180))
    d.text((65, 130), "Notepad", fill=(255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=70)
    frame = Frame(jpeg=buf.getvalue(), width=1280, height=720, t=0.0)
    p = get_provider(cfg.provider, cfg)
    prompt = system_prompt(space=p.coordinate_space, platform="windows", language="ko", draw=False)
    msgs = [Message("system", prompt), Message("user", "메모장을 열고 안녕하세요 라고 입력해줘")]
    chunks = [c async for c in p.stream(msgs, images=[frame], max_tokens=800)]
    text = "".join(chunks)
    parsed = parse_all(text, width=1280, height=720, space=p.coordinate_space)
    return {"text": text, "parsed": [repr(x)[:300] for x in parsed], "space": p.coordinate_space}

async def main():
    say("MODE", mode, "reasoning_effort=", repr(cfg.reasoning_effort), "key_set=", bool(cfg.api_key("vllm")))
    if mode.startswith("planner"):
        await timed("PLANNER", planner, 90)
        return
    dec = get_decider(cfg.decider, cfg)
    q = [dq.addressed_to_agent()]
    if mode == "default":
        await timed("DECIDER addressed", lambda: dec.decide(q, text="메모장을 열고 안녕하세요 라고 입력해줘"), 60)
    else:
        await timed("DECIDER addressed", lambda: dec.decide(q, text="메모장을 열고 안녕하세요 라고 입력해줘"), 60)
        await timed("DECIDER unrelated", lambda: dec.decide(q, text="오늘 저녁 뭐 먹지"), 60)
        await timed("DECIDER partial addressed", lambda: dec.decide(q + [INTENT_COMPLETE], text="계산기를 열어서 47 곱하기 29를 계산해줘"), 60)

asyncio.run(main())
