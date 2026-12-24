"""تشغيل الأوامر: قراءة المخرجات سطر بسطر، وإيقاف الشغل بضغطة."""
from __future__ import annotations

import os
import subprocess
import threading
import time

IS_WINDOWS = os.name == "nt"


class Job:
    """أمر واحد شغال. البيرجع منه المخرجات لصاحبها عن طريق on_line."""

    def __init__(self, argv, cwd, on_line=None, on_done=None, show_window=False):
        self.argv = list(argv)
        self.cwd = cwd
        self.on_line = on_line or (lambda s: None)
        self.on_done = on_done or (lambda code, stopped: None)
        self.show_window = show_window
        self.proc = None
        self.stopped = False
        self.started_at = None
        self._thread = None

    # ------------------------------------------------------------------ start
    def start(self):
        flags = 0
        if IS_WINDOWS:
            flags = subprocess.CREATE_NEW_PROCESS_GROUP
            if not self.show_window:
                flags |= 0x08000000  # CREATE_NO_WINDOW
        self.started_at = time.time()
        self.proc = subprocess.Popen(
            self.argv,
            cwd=self.cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
            universal_newlines=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
        )
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()
        return self

    def _pump(self):
        try:
            if self.proc.stdout is not None:
                for line in self.proc.stdout:
                    if self.stopped:
                        break
                    self.on_line(line.rstrip("\r\n"))
        except Exception as exc:  # pragma: no cover - نادرة
            self.on_line("[خطأ في قراءة المخرجات: %s]" % exc)
        code = self.proc.wait()
        self.on_done(code, self.stopped)

    # ------------------------------------------------------------------- stop
    def stop(self):
        if not self.proc or self.proc.poll() is not None:
            return False
        self.stopped = True
        try:
            if IS_WINDOWS:
                subprocess.run(
                    ["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                    capture_output=True,
                    creationflags=0x08000000,
                )
            else:
                self.proc.terminate()
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass
        return True

    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)
