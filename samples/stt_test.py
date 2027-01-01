import asyncio, sys, time, wave
from freefall.audio.local_speech import LocalTranscription

async def main():
    stt = LocalTranscription("whisper:turbo", "ko")
    t0 = time.perf_counter()
    await stt.warm()
    print(f"WARM_S {time.perf_counter()-t0:.2f}")
    for path in sys.argv[1:]:
        with wave.open(path, "rb") as w:
            rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
            pcm = w.readframes(w.getnframes())
            dur = w.getnframes() / rate
        text = await stt.transcribe(pcm, rate)
        print(f"STT {path.split(chr(92))[-1]} audio_s={dur:.2f} rate={rate} ch={ch} bits={width*8} stt_ms={stt.last_ms:.0f} text={text}")
    # warm second pass to show steady-state latency
    for path in sys.argv[1:]:
        with wave.open(path, "rb") as w:
            rate = w.getframerate(); pcm = w.readframes(w.getnframes())
        text = await stt.transcribe(pcm, rate)
        print(f"STT2 {path.split(chr(92))[-1]} stt_ms={stt.last_ms:.0f} text={text}")

asyncio.run(main())