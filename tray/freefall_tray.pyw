# -*- coding: utf-8 -*-
"""Freefall 한국어 트레이 앱 (local wrapper).

Starts Freefall (voice, F9 push-to-talk) as a hidden child process and shows a
tray icon with a Korean menu. Preview (dry-run) is the default. Switching to
실제 조작 asks in a dialog instead of typing "live". Whole-screen consent is
checked with Freefall's own consent file; if it is missing, a dialog asks.
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import traceback
from ctypes import wintypes
from pathlib import Path

ROOT = Path(r"C:\AI-agents\freefall")
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
VENV_PYW = ROOT / ".venv" / "Scripts" / "pythonw.exe"
RUNS = ROOT / "runs"
TRAY_DIR = ROOT / "tray"
LOG = TRAY_DIR / "tray.log"
ICON = TRAY_DIR / "freefall-ko.ico"
APP_NAME = "Freefall 한국어"
STARTUP_LNK = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup\Freefall 한국어.lnk"

CREATE_NEW_CONSOLE = 0x00000010
CREATE_NEW_PROCESS_GROUP = 0x00000200
CTRL_BREAK_EVENT = 1
SW_HIDE = 0

user32 = ctypes.WinDLL("user32", use_last_error=True)

# Job object: every child Freefall dies if the tray process ends for any reason.
_job = None


def _ensure_job():
    global _job
    if _job is not None:
        return _job
    k = kernel32
    k.CreateJobObjectW.restype = wintypes.HANDLE
    job = k.CreateJobObjectW(None, None)
    if not job:
        return None

    class BASIC(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

    class EXT(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BASIC),
            ("IoInfo", IO),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    info = EXT()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        log("job limit failed")
    _job = job
    return job


def assign_to_job(pid: int) -> bool:
    job = _ensure_job()
    if not job:
        return False
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001
    h = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
    if not h:
        return False
    ok = bool(kernel32.AssignProcessToJobObject(job, h))
    kernel32.CloseHandle(h)
    return ok

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def foreground_elevated() -> bool:
    """True if the foreground window belongs to a process running as administrator."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ctypes.get_last_error() == 5  # access denied: likely higher integrity
    try:
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        token = wintypes.HANDLE()
        if not adv.OpenProcessToken(h, 0x0008, ctypes.byref(token)):
            return False
        try:
            elev = wintypes.DWORD()
            size = wintypes.DWORD()
            if adv.GetTokenInformation(token, 20, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(size)):
                return bool(elev.value)
            return False
        finally:
            kernel32.CloseHandle(token)
    finally:
        kernel32.CloseHandle(h)


def log(msg: str) -> None:
    try:
        TRAY_DIR.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def user_env(name: str) -> str | None:
    """Read a user environment variable from the registry (never logged)."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            val, _ = winreg.QueryValueEx(k, name)
            return str(val) if val else None
    except OSError:
        return None


# ---------------------------------------------------------------- consent
def consent_state() -> tuple[bool, str]:
    """(accepted, Korean disclosure) using Freefall's own consent storage."""
    from freefall.config import load_config
    from freefall import consent

    cfg = load_config()
    from freefall.providers import get_provider  # noqa: F401  (name resolution mirrors CLI)

    key = consent.consent_key(cfg.provider, cfg)
    ok = consent.is_accepted(consent.consent_path(cfg), key)
    text = consent.whole_screen_disclosure(cfg.provider, cfg)
    return ok, text


def save_consent() -> None:
    from freefall.config import load_config
    from freefall import consent

    cfg = load_config()
    path = consent.consent_path(cfg)
    accepted, scope = consent.load_consent(path)
    prior = accepted if (accepted is not None and scope >= consent.CONSENT_SCOPE) else set()
    consent.save_consent(path, prior | {consent.consent_key(cfg.provider, cfg)}, consent.CONSENT_SCOPE)


# ---------------------------------------------------------------- dialogs
def ask_yes_no(title: str, text: str) -> bool:
    MB_YESNO = 0x04
    MB_ICONWARNING = 0x30
    MB_TOPMOST = 0x40000
    MB_SETFOREGROUND = 0x10000
    MB_DEFBUTTON2 = 0x100
    r = user32.MessageBoxW(None, text, title, MB_YESNO | MB_ICONWARNING | MB_TOPMOST | MB_SETFOREGROUND | MB_DEFBUTTON2)
    return r == 6


def show_info(title: str, text: str) -> None:
    user32.MessageBoxW(None, text, title, 0x40 | 0x40000 | 0x10000)


# ---------------------------------------------------------------- child
class Child:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.console_pid: int | None = None

    def start(self, live: bool, on_line) -> None:
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        for n in list(env):
            if n.startswith("FREEFALL_KO_"):
                env.pop(n)
        key = user_env("DGX_API_KEY") or env.get("DGX_API_KEY")
        if key:
            env["DGX_API_KEY"] = key
        args = [str(VENV_PY), "-u", "-m", "freefall.cli", "run", "--voice"]
        args += ["--live", "--yes-live"] if live else ["--dry-run"]
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = SW_HIDE
        # A hidden console lets 중지 send Ctrl+Break, so Freefall shuts down
        # normally and releases any held keys.
        self.proc = subprocess.Popen(
            args,
            cwd=str(ROOT),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP,
            startupinfo=si,
        )
        self.console_pid = self.proc.pid
        log(f"child in job={assign_to_job(self.proc.pid)}")
        threading.Thread(target=self._read, args=(self.proc, on_line), daemon=True).start()
        log(f"child started pid={self.proc.pid} live={live}")

    def _read(self, proc, on_line) -> None:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            try:
                on_line(line)
            except Exception:
                log("on_line error: " + traceback.format_exc())
        code = proc.wait()
        on_line(f"__EXIT__ {code}")

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self, graceful_s: float = 6.0) -> None:
        p = self.proc
        if p is None or p.poll() is not None:
            return
        sent = False
        try:
            kernel32.FreeConsole()
            if kernel32.AttachConsole(p.pid):
                kernel32.SetConsoleCtrlHandler(None, True)
                sent = bool(kernel32.GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, 0))
                kernel32.FreeConsole()
                kernel32.SetConsoleCtrlHandler(None, False)
        except Exception:
            log("ctrl-break error: " + traceback.format_exc())
        log(f"stop pid={p.pid} ctrl_break_sent={sent}")
        try:
            p.wait(graceful_s if sent else 0.1)
            log(f"child exited code={p.returncode} after stop")
            return
        except subprocess.TimeoutExpired:
            pass
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        log(f"child killed pid={p.pid}")


# ---------------------------------------------------------------- app
class TrayApp:
    def __init__(self) -> None:
        self.live = False
        self.child = Child()
        self.events: queue.Queue = queue.Queue()
        self.status = "시작 중"
        self.last_text = ""
        self.user_stopped = False
        self.quitting = False
        self.icon = None
        self.session_file: Path | None = None
        self.session_pos = 0
        self.restarts = 0
        self.last_start = 0.0
        self.overlay = None
        self.detail = ""
        self.cmds: list[str] = []
        self.f9_down = False
        self.f9_seen = False
        self.ptt_vk = 0x78
        self.ptt_name = "Ctrl+Shift+Space"
        self.ptt_combo = True
        try:
            sys.path.insert(0, str(ROOT / "src"))
            from freefall.audio.ko_voice import load as _ko_load

            _s = _ko_load()
            self.ptt_name = _s.label
            self.ptt_combo = _s.combo
            self.ptt_vk = _s.vk
        except Exception:
            log("ptt settings read error: " + traceback.format_exc())
        self.elevated_hint = False

    # notifications
    def notify(self, text: str, title: str = APP_NAME) -> None:
        try:
            if self.icon is not None:
                self.icon.notify(text[:250], title)
            log(f"notify: {title} | {text[:120]}")
        except Exception:
            log("notify error: " + traceback.format_exc())

    def mode_name(self) -> str:
        return "실제 조작 모드" if self.live else "미리보기 모드"

    def set_status(self, s: str) -> None:
        self.status = s
        self.push_overlay()
        try:
            if self.icon is not None:
                self.icon.title = f"{APP_NAME} - {self.mode_name()} - {s}"[:127]
                self.icon.update_menu()
        except Exception:
            pass

    def push_overlay(self, **extra) -> None:
        if self.overlay is None:
            return
        fields = {"mode": "live" if self.live else "preview", "state": self.status, "detail": self.detail}
        fields.update(extra)
        try:
            self.overlay.update(**fields)
        except Exception:
            pass

    def overlay_stop(self) -> None:
        self.on_stop(None, None)

    def overlay_toggle_mode(self) -> None:
        if self.live:
            self.on_preview(None, None)
        else:
            self.on_live(None, None)

    def on_overlay_toggle(self, icon, item) -> None:
        if self.overlay is not None:
            self.overlay.toggle()

    def check_elevated(self) -> None:
        now = time.time()
        if now - getattr(self, "_elev_t", 0) < 2:
            return
        self._elev_t = now
        elevated = foreground_elevated()
        if elevated and not self.elevated_hint:
            self.elevated_hint = True
            log("foreground window is elevated; keys may not be read")
            self.push_overlay(hint="관리자 창이 앞에 있으면 키를 못 읽습니다")
        elif not elevated and self.elevated_hint:
            self.elevated_hint = False
            self.push_overlay(hint="")

    def poll_f9(self) -> None:
        if self.ptt_combo:
            def kd(vk):
                return bool(user32.GetAsyncKeyState(vk) & 0x8000)
            ctrl = kd(0x11) or kd(0xA2) or kd(0xA3)
            shift = kd(0x10) or kd(0xA0) or kd(0xA1)
            down = ctrl and shift and kd(0x20)
        else:
            down = bool(user32.GetAsyncKeyState(self.ptt_vk) & 0x8000)
        if down == self.f9_down:
            return
        self.f9_down = down
        self.f9_seen = True
        stamp = time.strftime("%H:%M:%S")
        log(f"{self.ptt_name} {'down' if down else 'up'} (tray poll)")
        self.push_overlay(key=f"{self.ptt_name} {'눌림' if down else '뗌'} {stamp}")

    def follow_child_key_log(self) -> None:
        """Space hidden by the hook is not visible to GetAsyncKeyState, so mirror the child's key log."""
        try:
            size = LOG.stat().st_size
        except OSError:
            return
        pos = getattr(self, "_keylog_pos", None)
        if pos is None or size < pos:
            self._keylog_pos = size
            return
        if size == pos:
            return
        with LOG.open("r", encoding="utf-8", errors="replace") as f:
            f.seek(pos)
            data = f.read()
            self._keylog_pos = f.tell()
        for line in data.splitlines():
            if "(Freefall child)" in line and (" down " in line or " up " in line):
                stamp = line[11:19]
                state = "눌림" if " down " in line else "뗌"
                self.push_overlay(key=f"{self.ptt_name} {state} {stamp}")

    # child output
    def on_line(self, line: str) -> None:
        self.events.put(("line", line))

    def handle_line(self, line: str) -> None:
        if line.startswith("__EXIT__"):
            code = line.split()[-1]
            log(f"child exit observed code={code}")
            if self.quitting or self.user_stopped:
                self.set_status("중지됨")
                return
            # Voice mode ends after one spoken request; start listening again.
            if time.time() - self.last_start < 8:
                self.restarts += 1
            else:
                self.restarts = 0
            if self.restarts >= 3:
                self.user_stopped = True
                self.set_status("오류")
                self.notify(f"Freefall이 바로 종료됩니다 (코드 {code}). 로그 폴더를 확인하세요.", "오류")
                return
            self.start_child()
            return
        if "session " in line and "freefall " in line:
            sid = line.rsplit("session ", 1)[-1].strip()
            self.session_file = RUNS / f"{sid}.jsonl"
            self.session_pos = 0
        if "누르는 동안 듣는 중" in line:
            self.set_status("듣는 중")
            self.detail = ""
            self.push_overlay()
            self.notify("듣는 중")
        elif line.strip() == "인식 중...":
            self.set_status("인식 중...")
        elif "마이크 입력 수신 중" in line:
            self.set_status(f"대기 중 ({self.ptt_name}를 누른 채 말하세요)")
            self.detail = line.split("] ", 1)[-1]
            self.push_overlay()
        elif "너무 짧게 눌렀습니다" in line or "말소리가 들리지 않았습니다" in line or "인식된 말이 없습니다" in line:
            self.set_status(f"대기 중 ({self.ptt_name}를 누른 채 말하세요)")
            self.detail = line.split("] ", 1)[-1]
            self.push_overlay()
        elif re.search(r"\] cmd \d+\.\d+", line):
            cmd = line.split("] ", 1)[-1].strip()
            self.cmds.append(cmd)
            self.cmds = self.cmds[-4:]
            self.set_status("계획·실행 중")
            self.detail = "\n".join(self.cmds)
            self.push_overlay()
        elif line.startswith("인식 결과:"):
            self.last_text = line
            self.notify(line, "인식 결과")
        elif "task:" in line and "] task:" in line:
            self.cmds = []
            self.set_status("계획·실행 중: " + line.split("task:", 1)[1].strip())
            self.detail = ""
            self.push_overlay()
            self.notify(line.split("task:", 1)[1].strip(), "실행 중")
        elif "KILL SWITCH" in line:
            self.set_status("중지됨")
            self.notify("Esc 두 번으로 중지했습니다.", "중지")
        elif "voice input unavailable" in line or "speech-to-text failed" in line or "voice decision failed" in line:
            self.set_status("오류")
            self.notify(line, "오류")

    def poll_session(self) -> None:
        f = self.session_file
        if f is None or not f.exists():
            return
        try:
            with f.open("r", encoding="utf-8") as fh:
                fh.seek(self.session_pos)
                data = fh.read()
                self.session_pos = fh.tell()
        except OSError:
            return
        for raw in data.splitlines():
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            t = e.get("type")
            if t == "voice" and e.get("event") == "final" and e.get("mode") == "ptt":
                pass  # stdout already announced 인식 결과
            elif t == "timing" and e.get("command"):
                cmd = f"cmd {e.get('turn')}.{e.get('index')}  {e.get('command')}"
                if cmd not in self.cmds:
                    self.cmds.append(cmd)
                    self.cmds = self.cmds[-4:]
                self.set_status("계획·실행 중")
                self.detail = "\n".join(self.cmds)
                self.push_overlay()
            elif t == "asked":
                self.set_status("질문: " + str(e.get("said", "")))
                self.detail = ""
                self.push_overlay()
                self.notify(str(e.get("said", "")), "질문")
            elif t == "run_done":
                st = e.get("status")
                if st == "asked":
                    continue
                label = {
                    "done": "완료",
                    "unverified": "완료 (화면으로 확인 못 함)",
                    "stopped": "중지됨",
                    "error": "오류",
                }.get(st, f"끝남 ({st})")
                if st in ("done",):
                    label = "완료"
                elif st == "unverified":
                    label = "미완료 (미리보기에서는 화면이 바뀌지 않아 확인 못 함)" if not self.live else "미완료 (화면으로 확인 못 함)"
                summary = str(e.get("summary") or "")
                self.set_status(label)
                reason = str(e.get("error") or "")
                self.detail = (summary + (("\n이유: " + reason) if reason else "")).strip()
                self.push_overlay()
                self.notify((label + (": " + summary if summary else "")), "작업 결과")

    # control
    def start_child(self) -> None:
        self.last_start = time.time()
        self.user_stopped = False
        try:
            self.child.start(self.live, self.on_line)
            self.detail = ""
            self.set_status(f"대기 중 ({self.ptt_name}를 누른 채 말하세요)")
        except Exception as exc:
            self.set_status("오류")
            self.notify(f"Freefall을 시작하지 못했습니다: {type(exc).__name__}", "오류")
            log(traceback.format_exc())

    def ensure_consent(self) -> bool:
        try:
            ok, text = consent_state()
        except Exception:
            log("consent check error: " + traceback.format_exc())
            ok, text = False, "전체 화면을 DGX로 보냅니다."
        if ok:
            return True
        msg = (
            "Freefall은 화면 전체가 보입니다. 창 하나만 보는 것이 아닙니다.\n"
            "화면 사진을 DGX 서버의 qwen4 모델로 보내 여러 앱에서 작업합니다.\n\n"
            "계속할까요?"
        )
        if ask_yes_no("전체 화면 공유 확인", msg):
            save_consent()
            log("consent accepted in dialog")
            return True
        log("consent declined in dialog")
        return False

    def restart(self) -> None:
        self.child.stop()
        self.restarts = 0
        self.start_child()

    # menu actions
    def on_status(self, icon, item) -> None:
        pid = self.child.proc.pid if self.child.running() else None
        text = (
            f"모드: {self.mode_name()}\n"
            f"상태: {self.status}\n"
            f"Freefall 프로세스: {pid if pid else '실행 중이 아님'}\n"
            f"음성: {self.ptt_name} 를 누른 채로 말하고 떼면 인식합니다.\n"
            + (f"마지막: {self.last_text}\n" if self.last_text else "")
        )
        threading.Thread(target=show_info, args=("Freefall 한국어 상태", text), daemon=True).start()

    def on_preview(self, icon, item) -> None:
        if not self.live and self.child.running():
            return
        self.live = False
        self.notify("미리보기 모드로 바꿉니다. 마우스와 키보드는 움직이지 않습니다.")
        self.restart()

    def on_live(self, icon, item) -> None:
        if self.live and self.child.running():
            return

        def go() -> None:
            ok = ask_yes_no(
                "실제 조작 모드",
                "실제 조작 모드에서는 Freefall이 이 PC의 마우스와 키보드를 직접 움직입니다.\n"
                "Esc 를 1초 안에 두 번 누르면 멈춥니다.\n\n실제 조작 모드로 바꿀까요?",
            )
            if ok:
                self.live = True
                self.notify("실제 조작 모드입니다. 마우스와 키보드가 실제로 움직입니다.", "실제 조작 모드")
                self.restart()
            else:
                self.notify("미리보기 모드를 유지합니다.")

        threading.Thread(target=go, daemon=True).start()

    def on_stop(self, icon, item) -> None:
        self.user_stopped = True
        self.child.stop()
        self.detail = "모드를 다시 고르면 다시 시작합니다."
        self.set_status("중지됨")
        self.notify("중지했습니다. 모드를 다시 고르면 다시 시작합니다.")

    def on_logs(self, icon, item) -> None:
        RUNS.mkdir(exist_ok=True)
        os.startfile(str(RUNS))

    def autostart_on(self, item=None) -> bool:
        return STARTUP_LNK.exists()

    def on_autostart(self, icon, item) -> None:
        try:
            if STARTUP_LNK.exists():
                STARTUP_LNK.unlink()
                self.notify("Windows 시작 시 자동 실행을 껐습니다.")
            else:
                make_shortcut(STARTUP_LNK)
                self.notify("Windows 시작 시 자동 실행을 켰습니다.")
        except Exception as exc:
            self.notify(f"자동 실행 설정을 바꾸지 못했습니다: {type(exc).__name__}", "오류")
        icon.update_menu()

    def on_quit(self, icon, item) -> None:
        self.quitting = True
        self.child.stop()
        icon.stop()

    def worker(self) -> None:
        while not self.quitting:
            try:
                kind, line = self.events.get(timeout=0.5)
                self.handle_line(line)
            except queue.Empty:
                pass
            except Exception:
                log("worker error: " + traceback.format_exc())
            try:
                self.poll_session()
            except Exception:
                log("poll error: " + traceback.format_exc())
            try:
                self.check_elevated()
            except Exception:
                log("elevation check error: " + traceback.format_exc())
            try:
                self.poll_f9()
            except Exception:
                log("f9 poll error: " + traceback.format_exc())
            try:
                self.follow_child_key_log()
            except Exception:
                log("key log follow error: " + traceback.format_exc())

    def run(self) -> None:
        import pystray
        from PIL import Image

        menu = pystray.Menu(
            pystray.MenuItem(lambda item: f"상태: {self.mode_name()} / {self.status}", None, enabled=False),
            pystray.MenuItem("상태 표시", self.on_status, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("미리보기 모드", self.on_preview, checked=lambda item: not self.live, radio=True),
            pystray.MenuItem("실제 조작 모드", self.on_live, checked=lambda item: self.live, radio=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("중지", self.on_stop),
            pystray.MenuItem("상태 창 보이기/숨기기", self.on_overlay_toggle),
            pystray.MenuItem("로그 폴더 열기", self.on_logs),
            pystray.MenuItem("Windows 시작 시 자동 실행", self.on_autostart, checked=self.autostart_on),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("종료", self.on_quit),
        )
        self.icon = pystray.Icon("freefall-ko", Image.open(ICON), APP_NAME, menu)

        def setup(icon) -> None:
            icon.visible = True
            log("tray icon visible")
            if not self.ensure_consent():
                self.set_status("전체 화면 공유에 동의하지 않아 시작하지 않음")
                self.notify("전체 화면 공유에 동의하지 않아 Freefall을 시작하지 않았습니다.")
                return
            if not (user_env("DGX_API_KEY") or os.environ.get("DGX_API_KEY")):
                self.set_status("DGX_API_KEY 없음")
                self.notify("DGX_API_KEY 가 없습니다. setx 로 저장한 뒤 다시 시작하세요.", "오류")
                return
            self.start_child()
            self.notify(f"미리보기 모드로 시작했습니다. {self.ptt_name} 를 누른 채로 말하세요.")

        threading.Thread(target=self.worker, daemon=True).start()
        try:
            sys.path.insert(0, str(TRAY_DIR))
            from overlay import Overlay

            self.overlay = Overlay(self.overlay_stop, self.overlay_toggle_mode, log)
            self.overlay.start()
            self.push_overlay(key=f"{self.ptt_name}: 아직 눌림 없음")
            log(f"PTT key: {self.ptt_name}")
        except Exception:
            log("overlay error: " + traceback.format_exc())
        self.icon.run(setup=setup)
        if self.overlay is not None:
            self.overlay.close()
        self.quitting = True
        self.child.stop()
        log("tray exited")


def make_shortcut(path: Path) -> None:
    import win32com.client  # not installed; fall back to PowerShell

    raise RuntimeError("unused")


def make_shortcut(path: Path) -> None:  # noqa: F811
    path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        "$s = New-Object -ComObject WScript.Shell; "
        f"$l = $s.CreateShortcut('{path}'); "
        f"$l.TargetPath = '{VENV_PYW}'; "
        f"$l.Arguments = '\"{TRAY_DIR / 'freefall_tray.pyw'}\"'; "
        f"$l.WorkingDirectory = '{ROOT}'; "
        f"$l.IconLocation = '{ICON},0'; "
        "$l.WindowStyle = 7; "
        f"$l.Description = '{APP_NAME}'; "
        "$l.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=0x08000000)


def already_running() -> bool:
    kernel32.CreateMutexW(None, False, "Local\\FreefallKoTray")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def main() -> None:
    if already_running():
        log("second launch: already running")
        try:
            from winotify import Notification  # optional
        except Exception:
            pass
        show_balloon_once()
        return
    log("tray starting")
    TrayApp().run()


def show_balloon_once() -> None:
    """Second launch: brief tray balloon saying it is already running."""
    try:
        import pystray
        from PIL import Image

        ic = pystray.Icon("freefall-ko-second", Image.open(ICON), APP_NAME)
        done = threading.Event()

        def setup(icon):
            icon.visible = True
            icon.notify("Freefall 한국어가 이미 실행 중입니다. 작업 표시줄의 트레이 아이콘을 보세요.", APP_NAME)
            time.sleep(4)
            icon.stop()
            done.set()

        ic.run(setup=setup)
    except Exception:
        log("second-launch notice error: " + traceback.format_exc())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("fatal: " + traceback.format_exc())
