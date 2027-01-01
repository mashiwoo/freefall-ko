# -*- coding: utf-8 -*-
"""Always-on-top Korean status overlay for the Freefall tray app."""
from __future__ import annotations

import ctypes
import queue
import threading
import tkinter as tk

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

user32 = ctypes.WinDLL("user32", use_last_error=True)


class Overlay:
    def __init__(self, on_stop, on_toggle_mode, log):
        self.on_stop = on_stop
        self.on_toggle_mode = on_toggle_mode
        self.log = log
        self.q: queue.Queue = queue.Queue()
        self.thread = threading.Thread(target=self._run, name="freefall-overlay", daemon=True)
        self.visible = True
        self.ready = threading.Event()

    def start(self) -> None:
        self.thread.start()
        self.ready.wait(5)

    def update(self, **fields) -> None:
        self.q.put(("update", fields))

    def show(self) -> None:
        self.q.put(("show", None))

    def hide(self) -> None:
        self.q.put(("hide", None))

    def toggle(self) -> None:
        self.q.put(("toggle", None))

    def close(self) -> None:
        self.q.put(("close", None))

    def _run(self) -> None:
        try:
            self.root = tk.Tk()
        except Exception as exc:
            self.log(f"overlay failed to start: {exc}")
            self.ready.set()
            return
        r = self.root
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", 0.92)
        r.configure(bg="#1b1f27")
        self.mode = tk.Label(r, text="미리보기 모드", fg="#ffffff", bg="#1f7a3a", font=("Malgun Gothic", 11, "bold"), anchor="w", padx=10, pady=4)
        self.mode.pack(fill="x")
        self.state = tk.Label(r, text="시작 중", fg="#ffffff", bg="#1b1f27", font=("Malgun Gothic", 12, "bold"), anchor="w", justify="left", padx=10, pady=6, wraplength=340)
        self.state.pack(fill="x")
        self.detail = tk.Label(r, text="", fg="#c9d1dc", bg="#1b1f27", font=("Malgun Gothic", 9), anchor="w", justify="left", padx=10, wraplength=340)
        self.detail.pack(fill="x")
        self.key = tk.Label(r, text="Ctrl+Shift+Space: 아직 눌림 없음", fg="#9aa4b2", bg="#1b1f27", font=("Malgun Gothic", 9), anchor="w", padx=10, pady=2)
        self.key.pack(fill="x")
        self.hint = tk.Label(r, text="", fg="#ffb454", bg="#1b1f27", font=("Malgun Gothic", 9), anchor="w", padx=10, wraplength=340)
        self.hint.pack(fill="x")
        bar = tk.Frame(r, bg="#1b1f27")
        bar.pack(fill="x", padx=8, pady=(2, 8))
        for text, cmd in (("중지", self._stop), ("모드 전환", self._toggle_mode), ("숨기기", self.hide)):
            b = tk.Button(bar, text=text, command=cmd, bg="#2c3340", fg="#ffffff", activebackground="#3a4354", activeforeground="#ffffff", relief="flat", font=("Malgun Gothic", 9), padx=8, takefocus=0)
            b.pack(side="left", padx=3)
        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label="중지", command=self._stop)
        self.menu.add_command(label="모드 전환", command=self._toggle_mode)
        self.menu.add_command(label="숨기기", command=self.hide)
        for w in (r, self.mode, self.state, self.detail, self.key):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)
            w.bind("<Button-3>", self._popup)
        r.update_idletasks()
        self._place()
        self._no_activate()
        self.log("overlay shown")
        self.ready.set()
        r.after(80, self._pump)
        r.mainloop()

    def _place(self) -> None:
        r = self.root
        r.update_idletasks()
        w = max(r.winfo_width(), 360)
        h = max(r.winfo_height(), 150)
        sw = r.winfo_screenwidth()
        sh = r.winfo_screenheight()
        x = sw - w - 16
        y = sh - h - 64  # above the taskbar
        r.geometry(f"{w}x{h}+{x}+{y}")

    def _hwnd(self) -> int:
        self.root.update_idletasks()
        hwnd = user32.GetParent(self.root.winfo_id())
        return hwnd or self.root.winfo_id()

    def _no_activate(self) -> None:
        try:
            hwnd = self._hwnd()
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        except Exception as exc:
            self.log(f"overlay style failed: {exc}")

    def _drag_start(self, e) -> None:
        self._dx = e.x_root - self.root.winfo_x()
        self._dy = e.y_root - self.root.winfo_y()

    def _drag_move(self, e) -> None:
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _popup(self, e) -> None:
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def _stop(self) -> None:
        threading.Thread(target=self.on_stop, daemon=True).start()

    def _toggle_mode(self) -> None:
        threading.Thread(target=self.on_toggle_mode, daemon=True).start()

    def _pump(self) -> None:
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "update":
                    if "mode" in data:
                        live = data["mode"] == "live"
                        self.mode.configure(text="실제 조작 모드" if live else "미리보기 모드", bg="#b3261e" if live else "#1f7a3a")
                    if "state" in data:
                        self.state.configure(text=data["state"])
                    if "detail" in data:
                        self.detail.configure(text=data["detail"])
                    if "key" in data:
                        self.key.configure(text=data["key"])
                    if "hint" in data:
                        self.hint.configure(text=data["hint"])
                    if self.visible:
                        self._resize_keep_corner()
                elif kind == "show":
                    self.root.deiconify()
                    self.root.attributes("-topmost", True)
                    self.visible = True
                    self._no_activate()
                elif kind == "hide":
                    self.root.withdraw()
                    self.visible = False
                    self.log("overlay hidden")
                elif kind == "toggle":
                    if self.visible:
                        self.root.withdraw()
                        self.visible = False
                    else:
                        self.root.deiconify()
                        self.visible = True
                    self.log(f"overlay visible={self.visible}")
                elif kind == "close":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        except Exception as exc:
            self.log(f"overlay update error: {exc}")
        self.root.after(80, self._pump)

    def _resize_keep_corner(self) -> None:
        r = self.root
        r.update_idletasks()
        w = max(r.winfo_reqwidth(), 360)
        h = r.winfo_reqheight()
        right = r.winfo_x() + r.winfo_width()
        bottom = r.winfo_y() + r.winfo_height()
        r.geometry(f"{w}x{h}+{right - w}+{bottom - h}")
