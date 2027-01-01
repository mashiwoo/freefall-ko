"""Freefall microphone diagnostic. Audio stays in memory; no agent actions."""
import argparse
import asyncio
import sys
import time
from contextlib import aclosing

import sounddevice as sd

from freefall.audio.sources import mic_chunks, wav_chunks
from freefall.audio.vad import EnergyVAD, rms_dbfs
from freefall.config import load_config


def say(*args):
    print(*args, flush=True)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--wav")
    ap.add_argument("--levels-only", action="store_true")
    ap.add_argument("--devices-only", action="store_true")
    args = ap.parse_args()
    cfg = load_config()

    idx = sd.default.device[0]
    dev = sd.query_devices(idx, "input")
    api = sd.query_hostapis(dev["hostapi"])["name"]
    say(f"기본 입력: [{idx}] {dev['name']} / {api} / 장치 기본 {int(dev['default_samplerate'])} Hz")
    try:
        sd.check_input_settings(device=idx, channels=1, dtype="int16", samplerate=16000)
        say("Freefall 입력 형식 16000 Hz, 모노, int16: 지원됨")
    except Exception as e:
        say(f"입력 형식 확인 실패: {type(e).__name__}: {e}")
    say(f"VAD 기준: -45 dBFS와 배경 소음+12 dBFS 중 큰 값보다 큰 소리가 90 ms 이상이어야 함")
    if args.devices_only:
        return

    stt = None
    if not args.levels_only:
        from freefall.audio.local_speech import LocalTranscription
        stt = LocalTranscription(cfg.stt, cfg.stt_language)
        say("음성 인식 모델을 불러오는 중입니다...")
        t = time.perf_counter()
        await stt.warm()
        say(f"모델 준비 완료 ({time.perf_counter()-t:.2f}초)")

    vad = EnergyVAD(rate=16000, hangover_per_s_ms=800.0 if cfg.voice_hangover != "fixed" else 0.0)
    segments = []
    chunks = 0
    peak = -120.0
    second_peak = -120.0
    starts = 0
    source = wav_chunks(args.wav, realtime=False) if args.wav else mic_chunks()
    say(f"지금부터 {args.seconds:g}초 동안 듣습니다. 헤드셋에 대고 \"메모장을 열고 안녕하세요\"라고 말씀하세요.")
    start = time.perf_counter()
    next_report = 1.0

    try:
        async with aclosing(source):
            async for pcm, rate in source:
                chunks += 1
                elapsed = time.perf_counter() - start if not args.wav else vad._t + len(pcm) / 2 / rate
                db = rms_dbfs(pcm)
                peak = max(peak, db)
                second_peak = max(second_peak, db)
                for ev in vad.feed(pcm, emit_speech=False):
                    if ev.kind == "start":
                        starts += 1
                        say(f"[{elapsed:5.2f}s] 말소리 시작 감지 ({db:.1f} dBFS)")
                    elif ev.kind == "end":
                        say(f"[{elapsed:5.2f}s] 말소리 끝 ({len(ev.pcm)/2/rate:.2f}초)")
                        segments.append((ev.pcm, rate))
                if elapsed >= next_report:
                    threshold = max(vad.min_db, vad.noise_db + vad.margin_db)
                    say(f"[{elapsed:5.2f}s] 최근 1초 최대 {second_peak:.1f} dBFS / 감지 기준 {threshold:.1f} dBFS / 배경 {vad.noise_db:.1f} dBFS")
                    second_peak = -120.0
                    next_report = elapsed + 1.0
                if elapsed >= args.seconds:
                    break
    except Exception as e:
        say(f"마이크 입력 오류: {type(e).__name__}: {e}")

    for ev in vad.flush():
        say(f"진단 종료 시점에 말을 끊어서 처리합니다 ({len(ev.pcm)/2/16000:.2f}초)")
        segments.append((ev.pcm, 16000))

    duration = time.perf_counter() - start
    say(f"입력 요약: {chunks}개 청크, 오디오 {vad._t:.2f}초, 경과 {duration:.2f}초, 최대 음량 {peak:.1f} dBFS, 말소리 감지 {starts}회")
    if chunks == 0:
        say("마이크에서 오디오 데이터가 들어오지 않았습니다.")
    elif not segments:
        say("말소리를 감지하지 못했습니다. 위 음량과 감지 기준을 비교해 주세요.")

    if stt is not None:
        for i, (pcm, rate) in enumerate(segments, 1):
            t = time.perf_counter()
            try:
                text = await stt.transcribe(pcm, rate)
                say(f"인식 {i}: {text!r} ({time.perf_counter()-t:.2f}초)")
            except Exception as e:
                say(f"인식 {i} 실패: {type(e).__name__}")
    segments.clear()
    say("진단 종료. 녹음 파일은 저장하지 않았고, 마우스나 키보드를 조작하지 않았습니다.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        say("진단을 중단했습니다.")
        sys.exit(130)
