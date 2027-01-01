import asyncio, time, wave
from freefall.config import load_config
from freefall.decide import get_decider
from freefall.audio.voice import VoicePipeline
from freefall.audio.local_speech import LocalTranscription

async def main():
    cfg = load_config()
    print("CONFIG", cfg.provider, cfg.decider, cfg.reasoning_effort, cfg.dry_run, flush=True)
    dec = get_decider(cfg.decider, cfg)
    pipe = VoicePipeline(stt=None, decider=dec)
    for text in ["메모장을 열고 안녕하세요 라고 입력해줘", "오늘 저녁 뭐 먹지"]:
        p, ms = await pipe._addressed(text)
        print(f"TEXT {text!r} probability={p} accepted={p is not None and p >= 0.5} time={ms/1000:.2f}s", flush=True)

    stt = LocalTranscription("whisper:turbo", "ko")
    await stt.warm()

    for name in ["ko1", "ko-unrelated"]:
        with wave.open(rf"C:\AI-agents\freefall\samples\{name}.wav", "rb") as w:
            rate = w.getframerate()
            pcm = w.readframes(w.getnframes())
        pcm = bytes(rate) + pcm + bytes(rate * 2 * 4)

        async def chunks():
            step = int(rate * 0.03) * 2
            start = time.monotonic()
            for i in range(0, len(pcm), step):
                yield pcm[i:i+step], rate
                await asyncio.sleep(0.03)

        calls = []
        real_decide = dec.decide
        async def logged(questions, **kw):
            t = time.perf_counter()
            try:
                ans = await real_decide(questions, **kw)
                calls.append((round(time.perf_counter()-t,2), [(a.name,a.probability) for a in ans]))
                return ans
            except BaseException as e:
                calls.append((round(time.perf_counter()-t,2), type(e).__name__))
                raise
        dec.decide = logged
        vp = VoicePipeline(stt=stt, decider=dec)
        t0 = time.perf_counter()
        try:
            events = await vp.run(chunks())
            for e in events:
                if e.kind != "partial":
                    print(f"WAV {name} event={e.kind} text={e.text!r} p={e.probability} stt={e.stt_ms/1000:.2f}s decide={e.decide_ms/1000:.2f}s", flush=True)
            print(f"WAV {name} total={time.perf_counter()-t0:.2f}s decision_failure={vp.had_final_decision_failure} calls={calls}", flush=True)
        finally:
            dec.decide = real_decide

asyncio.run(main())