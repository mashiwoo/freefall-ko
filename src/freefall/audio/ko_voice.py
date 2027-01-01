"""Korean push-to-talk and noise-gate settings for the Windows CLI (local addition).

Settings come from environment variables (set by start-freefall-ko.ps1) and,
if not set there, from ~/.config/freefall/config.toml. Freefall itself ignores
unknown keys in that file, so these extra keys are safe to keep there.

  FREEFALL_KO_PTT=1|0              push-to-talk on (default) or VAD mode
  FREEFALL_KO_PTT_KEY=F9           F8, F9, F10, SCROLLLOCK, PAUSE, XBUTTON1, XBUTTON2
  FREEFALL_KO_PTT_SUPPRESS=1|0     hide the PTT key from the foreground app
  FREEFALL_KO_VAD_MIN_DB=-45       absolute speech floor (dBFS)
  FREEFALL_KO_VAD_MARGIN_DB=18     dB above learned background noise
  FREEFALL_KO_VAD_START_MS=250     voiced time needed to open an utterance
  FREEFALL_KO_VAD_MAX_S=15         longest utterance before it is cut
"""

from __future__ import annotations

import asyncio
import ctypes
import os
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

KEYS: dict[str, int] = {
    "F8": 0x77,
    "F9": 0x78,
    "F10": 0x79,
    "SCROLLLOCK": 0x91,
    "PAUSE": 0x13,
    "XBUTTON1": 0x05,
    "XBUTTON2": 0x06,
}
ALIASES = {"SCROLL": "SCROLLLOCK", "SCROLL_LOCK": "SCROLLLOCK", "MOUSE4": "XBUTTON1", "MOUSE5": "XBUTTON2"}
COMBO_VK = {"SPACE": 0x20, "CTRL": 0x11, "SHIFT": 0x10, "ALT": 0x12}
MOD_GROUPS = {
    "CTRL": (0x11, 0xA2, 0xA3),
    "SHIFT": (0x10, 0xA0, 0xA1),
    "ALT": (0x12, 0xA4, 0xA5),
}

DEFAULTS = {
    "ptt": True,
    "ptt_key": "CTRL+SHIFT+SPACE",
    "ptt_suppress": True,
    "vad_min_db": -45.0,
    "vad_margin_db": 18.0,
    "vad_start_ms": 250,
    "vad_max_utterance_s": 15.0,
}
MIN_HOLD_S = 0.25  # shorter presses are ignored (accidental taps)
PREROLL_CHUNKS = 10  # 300 ms kept from before the key went down

# Read by the Windows input hook: the PTT key is not a user interrupt, and is
# hidden from the foreground app when suppress is on.
HOOK = {"vk": None, "suppress": False, "combo": False, "mods": (), "main": None, "ignore": set()}

# Key state seen by the low-level keyboard hook (virtual-key codes currently down).
HOOK_DOWN: set[int] = set()
_SPACE_HELD_BY_COMBO = {"down": False}


def _group_down_async(name: str) -> bool:
    return any(key_down(v) for v in MOD_GROUPS[name])


def _group_down_hook(name: str) -> bool:
    return any(v in HOOK_DOWN for v in MOD_GROUPS[name])


def combo_down() -> bool:
    """True while every key of the configured combo is held (hook state or async state)."""
    mods = HOOK.get("mods") or ()
    main = HOOK.get("main")
    if main is None:
        return False
    hook = all(_group_down_hook(m) for m in mods) and main in HOOK_DOWN
    async_ = all(_group_down_async(m) for m in mods) and key_down(main)
    return bool(hook or async_)


def hook_note(vk: int, down: bool) -> None:
    if down:
        HOOK_DOWN.add(vk)
    else:
        HOOK_DOWN.discard(vk)


def combo_suppress_space(vk: int, down: bool) -> bool:
    """Hide Space from the foreground app while the combo modifiers are held."""
    if not HOOK.get("combo") or not HOOK.get("suppress"):
        return False
    if vk != HOOK.get("main"):
        return False
    if down:
        mods = HOOK.get("mods") or ()
        held = all(_group_down_hook(m) or _group_down_async(m) for m in mods)
        if held:
            _SPACE_HELD_BY_COMBO["down"] = True
            return True
        return False
    if _SPACE_HELD_BY_COMBO["down"]:
        _SPACE_HELD_BY_COMBO["down"] = False
        return True
    return False


def is_ptt_interrupt_exempt(keycode: int) -> bool:
    """Combo modifiers never count as a user interrupt; Space only while the combo is held."""
    if not HOOK.get("combo"):
        return HOOK.get("vk") is not None and keycode == HOOK.get("vk")
    if keycode in HOOK.get("ignore", set()):
        return True
    if keycode == HOOK.get("main"):
        mods = HOOK.get("mods") or ()
        return all(_group_down_hook(m) or _group_down_async(m) for m in mods) or _SPACE_HELD_BY_COMBO["down"]
    return False

# Session log callback (telemetry event), set by the CLI before voice starts.
LOG = {"fn": None}


@dataclass
class KoVoice:
    ptt: bool = True
    ptt_key: str = "CTRL+SHIFT+SPACE"
    ptt_suppress: bool = True
    vad_min_db: float = -45.0
    vad_margin_db: float = 18.0
    vad_start_ms: int = 250
    vad_max_utterance_s: float = 15.0

    @property
    def parts(self) -> list[str]:
        return [x for x in self.ptt_key.split("+") if x]

    @property
    def combo(self) -> bool:
        return len(self.parts) > 1

    @property
    def label(self) -> str:
        names = {"CTRL": "Ctrl", "SHIFT": "Shift", "ALT": "Alt", "SPACE": "Space"}
        return "+".join(names.get(x, x) for x in self.parts)

    @property
    def vk(self) -> int:
        if self.combo:
            return COMBO_VK.get(self.parts[-1], 0x20)
        return KEYS[self.ptt_key]


def valid_key(val: str) -> bool:
    parts = [x for x in str(val).split("+") if x]
    if not parts:
        return False
    if len(parts) == 1:
        return parts[0] in KEYS
    mods, main = parts[:-1], parts[-1]
    return all(m in MOD_GROUPS for m in mods) and (main in COMBO_VK or main in KEYS) and len(set(parts)) == len(parts)


def _file_values() -> dict:
    path = Path.home() / ".config" / "freefall" / "config.toml"
    try:
        return tomllib.loads(path.read_bytes().decode("utf-8-sig"))
    except Exception:
        return {}


def _bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def load() -> KoVoice:
    fv = _file_values()
    out = KoVoice()
    for name, default in DEFAULTS.items():
        env = os.environ.get("FREEFALL_KO_" + name.upper())
        raw = env if env not in (None, "") else fv.get(name, default)
        try:
            if isinstance(default, bool):
                val = _bool(raw)
            elif isinstance(default, int):
                val = int(raw)
            elif isinstance(default, float):
                val = float(raw)
            else:
                val = str(raw).strip().upper().replace("-", "").replace(" ", "")
                val = "+".join(ALIASES.get(x, x) for x in val.split("+"))
        except (TypeError, ValueError):
            val = default
        if name == "ptt_key" and not valid_key(val):
            val = default
        setattr(out, name, val)
    if sys.platform != "win32":
        out.ptt = False
    return out


def _ko_trace(msg: str) -> None:
    """Local: record push-to-talk key changes for the tray app."""
    try:
        path = Path(r"C:\AI-agents\freefall\tray\tray.log")
        with path.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def key_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def ptt_down(s: "KoVoice") -> bool:
    if s.combo:
        return combo_down()
    return key_down(s.vk) or s.vk in HOOK_DOWN


def configure_hook(s: KoVoice) -> None:
    """Call before the input monitor starts so the hook knows the PTT key."""
    if s.ptt:
        HOOK["vk"] = s.vk
        HOOK["suppress"] = bool(s.ptt_suppress)
        HOOK["combo"] = s.combo
        if s.combo:
            HOOK["mods"] = tuple(s.parts[:-1])
            HOOK["main"] = s.vk
            ignore: set[int] = set()
            for m in s.parts[:-1]:
                ignore.update(MOD_GROUPS[m])
            HOOK["ignore"] = ignore
        else:
            HOOK["mods"] = ()
            HOOK["main"] = None
            HOOK["ignore"] = set()
    else:
        HOOK["vk"] = None
        HOOK["suppress"] = False
        HOOK["combo"] = False


def apply_vad(vad, s: KoVoice) -> None:
    vad.min_db = float(s.vad_min_db)
    vad.margin_db = float(s.vad_margin_db)
    vad.start_ms = int(s.vad_start_ms)
    vad.max_utterance_s = float(s.vad_max_utterance_s)


class PttSegmenter:
    """Pure state machine: mic chunks + key state -> finished utterances.

    Feed (pcm, down) for every chunk. Returns a finished utterance (bytes)
    when the key is released, or when the hold reaches max_s. Holds shorter
    than MIN_HOLD_S are dropped.
    """

    def __init__(self, rate: int = 16000, max_s: float = 15.0, min_hold_s: float = MIN_HOLD_S):
        self.rate = rate
        self.max_s = max_s
        self.min_hold_s = min_hold_s
        self.active = False
        self.buf = bytearray()
        self.pre: list[bytes] = []
        self.started = 0.0
        self.dropped_short = 0

    def _seconds(self) -> float:
        return len(self.buf) / 2 / self.rate

    def feed(self, pcm: bytes, down: bool, now: float | None = None) -> bytes | None:
        now = time.monotonic() if now is None else now
        if not self.active:
            if down:
                self.active = True
                self.started = now
                self.buf = bytearray(b"".join(self.pre))
                self.buf.extend(pcm)
            else:
                self.pre = (self.pre + [pcm])[-PREROLL_CHUNKS:]
            return None
        self.buf.extend(pcm)
        if not down or self._seconds() >= self.max_s:
            return self._finish(now, released=not down)
        return None

    def _finish(self, now: float, released: bool) -> bytes | None:
        data = bytes(self.buf)
        held = self._seconds()
        self.active = False
        self.buf = bytearray()
        self.pre = []
        if released and held < self.min_hold_s + PREROLL_CHUNKS * 0.03:
            self.dropped_short += 1
            return None
        return data


async def run_ptt(pipe, source, s: KoVoice, out, log=None, key_state=None) -> None:
    """Push-to-talk loop: record while the key is held, transcribe on release."""
    from .utterance import clean_transcript, heard_speech
    from .vad import rms_dbfs
    from .voice import VoiceEvent

    key_state = key_state or (lambda: ptt_down(s))
    seg: PttSegmenter | None = None
    start = time.monotonic()
    was_down = False
    async for pcm, rate in source:
        if seg is None:
            seg = PttSegmenter(rate=rate, max_s=s.vad_max_utterance_s)
            out(f"마이크 입력 수신 중 ({rate} Hz). {s.label} 키를 누른 채로 말씀하세요.")
        down = bool(key_state())
        if down != was_down:
            _ko_trace(f"{s.label} {'down' if down else 'up'} (Freefall child)")
        if down and not was_down and not seg.active:
            out(f"{s.label} 누르는 동안 듣는 중...")
        was_down = down
        done = seg.feed(pcm, down)
        if seg.dropped_short:
            seg.dropped_short = 0
            out(f"{s.ptt_key} 키를 너무 짧게 눌렀습니다. 누른 채로 말한 뒤 떼세요.")
        if done is None:
            continue
        audio_s = len(done) / 2 / rate
        if not heard_speech(done, rate):
            out(f"녹음 {audio_s:.1f}초 동안 말소리가 들리지 않았습니다. 다시 시도하세요.")
            if log:
                log("voice", mode="ptt", event="silent", audio_s=round(audio_s, 2))
            continue
        out("인식 중...")
        t0 = time.perf_counter()
        try:
            text = clean_transcript(await pipe.stt.transcribe(done, rate))
        except Exception as exc:
            pipe.stt_failures.append(type(exc).__name__)
            out(f"음성 인식 실패 ({type(exc).__name__}). 다시 말씀하세요.")
            if log:
                log("voice", mode="ptt", event="stt_error", error_type=type(exc).__name__)
            continue
        stt_ms = (time.perf_counter() - t0) * 1000
        if not text:
            out("인식된 말이 없습니다. 다시 말씀하세요.")
            if log:
                log("voice", mode="ptt", event="empty", audio_s=round(audio_s, 2), stt_ms=round(stt_ms))
            continue
        # The key press itself says the words are for the assistant, so the
        # "addressed to agent" check is skipped in push-to-talk mode.
        pipe.events.append(VoiceEvent("final", text, time.monotonic() - start, 1.0, stt_ms, 0.0))
        out(f"인식 결과: {text!r} (녹음 {audio_s:.1f}초, 인식 {stt_ms / 1000:.1f}초)")
        if log:
            log(
                "voice",
                mode="ptt",
                event="final",
                text=text,
                audio_s=round(audio_s, 2),
                stt_ms=round(stt_ms),
                peak_db=round(rms_dbfs(done), 1),
            )
        await pipe._emit(pipe.on_intent, text)
        await pipe._emit(pipe.on_final, text)
