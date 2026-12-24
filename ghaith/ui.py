"""واجهة غيث ديسكتوب.

شكل داكن هادي، شات في النص، ولوحة أدوات على الجنب بتشغّل بلندر وجودوت
بأوامر ثابتة مع معاينة قبل التنفيذ.
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import bridge, config, gateway, jobs, router, secret

# ------------------------------------------------------------------ الهوية البصرية
BG = "#0a0d12"
PANEL = "#0f151f"
CARD = "#151d2a"
BORDER = "#22304a"
TEXT = "#e9eff8"
MUTED = "#8b9bb4"
ACCENT = "#3b82f6"
ACCENT_DIM = "#1e3a63"
USER_BG = "#16324f"
OK = "#22c55e"
WARN = "#f59e0b"
DANGER = "#ef4444"

FONT_UI = ("Segoe UI", 10)
FONT_UI_B = ("Segoe UI", 10, "bold")
FONT_MSG = ("Segoe UI", 11)
FONT_META = ("Segoe UI", 8)
FONT_MONO = ("Consolas", 9)
FONT_TITLE = ("Segoe UI", 13, "bold")

SHAPE = None  # لو احتجنا تشكيل عربي في الواجهة بيتحط هنا وقت التشغيل


def shape(text: str) -> str:
    return SHAPE(text) if SHAPE else text


class GhaithApp(tk.Tk):
    def __init__(self, cfg: dict, demo: bool = False, autoclose_ms: int = 0,
                 demo_action: str = "", demo_run: bool = False):
        super().__init__()
        self.cfg = cfg
        self.demo = demo
        self.demo_action = demo_action
        self.demo_run = demo_run
        self.q = queue.Queue()
        self.history = []
        self.busy = False
        self.cancel_evt = None
        self.job = None
        self.tools = {"blender": "", "godot": ""}
        self._stream_open = False
        self._tools_visible = False
        self._test_label = None

        self.title("غيث — نسخة سطح المكتب")
        self.configure(bg=BG)
        self.geometry("1000x690+8+8" if demo else "1000x680+30+30")
        self.minsize(820, 560)
        self._icon()
        self._style()

        self._build_topbar()
        self._build_body()
        self._build_status()
        self._build_composer()
        self._build_tools_panel()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(40, self._pump)
        self.after(80, self._boot)

        if demo:
            self._fill_demo()
            if demo_run:
                self.after(1500, self._demo_job)
            if demo_action:
                self.after(1200, lambda: self.open_action(demo_action, {
                    "blend": str(Path.home() / "Desktop" / "school.blend"),
                    "start": 1, "end": 60}))
        if autoclose_ms:
            self.after(autoclose_ms, self._on_close)

    # ------------------------------------------------------------------ chrome
    def _icon(self):
        try:
            base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
            ico = Path(base) / "assets" / "ghaith.ico"
            if ico.is_file():
                self.iconbitmap(default=str(ico))
        except Exception:
            pass

    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure(".", background=BG, foreground=TEXT, font=FONT_UI)
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD)
        st.configure("TLabel", background=BG, foreground=TEXT, font=FONT_UI)
        st.configure("Muted.TLabel", background=BG, foreground=MUTED, font=FONT_META)
        st.configure("Card.TLabel", background=CARD, foreground=TEXT, font=FONT_UI)
        st.configure("TButton", background=CARD, foreground=TEXT, font=FONT_UI,
                     borderwidth=0, focusthickness=0, padding=(12, 7))
        st.map("TButton", background=[("active", BORDER)])
        st.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", font=FONT_UI_B,
                     borderwidth=0, padding=(14, 8))
        st.map("Accent.TButton", background=[("active", "#2f6fd0")])
        st.configure("Ghost.TButton", background=BG, foreground=MUTED, font=FONT_UI,
                     borderwidth=0, padding=(10, 6))
        st.map("Ghost.TButton", background=[("active", CARD)], foreground=[("active", TEXT)])
        st.configure("Danger.TButton", background="#3a1620", foreground="#ffb4b4",
                     font=FONT_UI_B, borderwidth=0, padding=(12, 7))
        st.map("Danger.TButton", background=[("active", "#54202d")])
        st.configure("TEntry", fieldbackground=CARD, foreground=TEXT, insertcolor=TEXT,
                     bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, padding=6)
        st.configure("TSeparator", background=BORDER)
        st.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                     arrowcolor=MUTED, bordercolor=BORDER)

    def _build_topbar(self):
        bar = tk.Frame(self, bg=PANEL, height=54)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)

        right = tk.Frame(bar, bg=PANEL)
        right.pack(side="right", padx=14)
        self.btn_tools = ttk.Button(right, text="الأدوات", style="Ghost.TButton",
                                    command=self.toggle_tools)
        self.btn_tools.pack(side="right", padx=(0, 4))
        ttk.Button(right, text="الإعدادات", style="Ghost.TButton",
                   command=self.open_settings).pack(side="right", padx=4)

        left = tk.Frame(bar, bg=PANEL)
        left.pack(side="left", padx=16)
        tk.Label(left, text="غيث", bg=PANEL, fg=TEXT, font=FONT_TITLE).pack(side="left")
        self.dot = tk.Canvas(left, width=10, height=10, bg=PANEL, highlightthickness=0)
        self.dot.pack(side="left", padx=(10, 6))
        self._dot = self.dot.create_oval(1, 1, 9, 9, fill=MUTED, outline="")
        self.lbl_conn = tk.Label(left, text="بيتحقق…", bg=PANEL, fg=MUTED, font=FONT_META)
        self.lbl_conn.pack(side="left")

    def _build_body(self):
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(side="top", fill="both", expand=True)

        wrap = tk.Frame(self.body, bg=BG)
        wrap.pack(side="right", fill="both", expand=True, padx=(0, 0), pady=(0, 0))

        self.chat = tk.Text(
            wrap, bg=BG, fg=TEXT, font=FONT_MSG, wrap="word", bd=0,
            highlightthickness=0, padx=18, pady=14, insertwidth=0,
            selectbackground=ACCENT_DIM, cursor="arrow",
        )
        self.chat.pack(side="left", fill="both", expand=True)
        self.chat.configure(state="disabled")

        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.chat.yview)
        sb.pack(side="right", fill="y")
        self.chat.configure(yscrollcommand=sb.set)

        self.chat.tag_configure("you_meta", foreground="#6fb3e0", font=FONT_META,
                                justify="right", spacing1=10)
        self.chat.tag_configure("you", foreground=TEXT, background=USER_BG, font=FONT_MSG,
                                justify="right", lmargin1=70, lmargin2=70, rmargin=2,
                                spacing1=2, spacing3=8)
        self.chat.tag_configure("g_meta", foreground=MUTED, font=FONT_META,
                                justify="right", spacing1=10)
        self.chat.tag_configure("g", foreground=TEXT, background=CARD, font=FONT_MSG,
                                justify="right", lmargin1=2, lmargin2=2, rmargin=70,
                                spacing1=2, spacing3=8)
        self.chat.tag_configure("sys", foreground=MUTED, font=FONT_META, justify="right",
                                spacing1=6, spacing3=6)
        self.chat.tag_configure("err", foreground="#ffb4b4", background="#2a1319",
                                font=FONT_MSG, justify="right", lmargin1=2, lmargin2=2,
                                rmargin=70, spacing1=2, spacing3=8)
        self.chat.tag_configure("cmd", foreground="#cfe3ff", background="#101a29",
                                font=FONT_MONO, justify="left", lmargin1=12, lmargin2=12,
                                rmargin=12, spacing1=4, spacing3=4)
        self.chat.tag_configure("out", foreground="#9fb3cc", background="#0c1219",
                                font=FONT_MONO, justify="left", lmargin1=12, lmargin2=12,
                                rmargin=12)
        self.chat.tag_configure("ok", foreground=OK, font=FONT_META, justify="right", spacing3=8)

        self._welcome()

    def _build_composer(self):
        wrap = tk.Frame(self, bg=PANEL)
        wrap.pack(side="bottom", fill="x")
        inner = tk.Frame(wrap, bg=PANEL)
        inner.pack(fill="x", padx=14, pady=10)

        self.btn_stop = ttk.Button(inner, text="قف", style="Danger.TButton", command=self.stop_all)
        self.btn_send = ttk.Button(inner, text="إرسال", style="Accent.TButton", command=self.send)

        self.entry = tk.Text(inner, height=2, bg=CARD, fg=TEXT, font=FONT_MSG, bd=0,
                             highlightthickness=1, highlightbackground=BORDER,
                             highlightcolor=BORDER, padx=10, pady=8, wrap="word",
                             insertbackground=TEXT)
        self.entry.pack(side="right", fill="x", expand=True, padx=(0, 8))
        self.btn_send.pack(side="right")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self.btn_stop.pack_forget()

        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<Shift-Return>", lambda e: None)
        self.entry.focus_set()

    def _build_status(self):
        bar = tk.Frame(self, bg=PANEL, height=26)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        self.lbl_status = tk.Label(bar, text="", bg=PANEL, fg=MUTED, font=FONT_META)
        self.lbl_status.pack(side="right", padx=14)

    # -------------------------------------------------------------- tools panel
    def _build_tools_panel(self):
        self.panel = tk.Frame(self.body, bg=PANEL, width=300)
        tk.Frame(self.panel, bg=BORDER, height=1).pack(side="top", fill="x")
        head = tk.Frame(self.panel, bg=PANEL)
        head.pack(side="top", fill="x", padx=12, pady=(12, 4))
        tk.Label(head, text="الأدوات", bg=PANEL, fg=TEXT, font=FONT_UI_B).pack(side="right")
        ttk.Button(head, text="إعادة البحث", style="Ghost.TButton",
                   command=self.rescan).pack(side="left")

        self.lbl_blender = tk.Label(self.panel, text="بلندر: بيتحقق…", bg=PANEL, fg=MUTED,
                                    font=FONT_META, justify="right", anchor="e", wraplength=270)
        self.lbl_blender.pack(fill="x", padx=12, pady=(6, 0))
        self.lbl_godot = tk.Label(self.panel, text="جودوت: بيتحقق…", bg=PANEL, fg=MUTED,
                                  font=FONT_META, justify="right", anchor="e", wraplength=270)
        self.lbl_godot.pack(fill="x", padx=12, pady=(2, 8))

        pick = tk.Frame(self.panel, bg=PANEL)
        pick.pack(fill="x", padx=12)
        ttk.Button(pick, text="مسار بلندر", style="Ghost.TButton",
                   command=lambda: self.pick_tool("blender")).pack(side="right", padx=(0, 6))
        ttk.Button(pick, text="مسار جودوت", style="Ghost.TButton",
                   command=lambda: self.pick_tool("godot")).pack(side="right")

        tk.Frame(self.panel, bg=BORDER, height=1).pack(fill="x", padx=12, pady=12)
        tk.Label(self.panel, text="أوامر جاهزة", bg=PANEL, fg=TEXT, font=FONT_UI_B,
                 anchor="e").pack(fill="x", padx=12)

        for key, label in (
            ("open_blend", "افتح ملف .blend"),
            ("run_script", "شغّل سكربت بايثون"),
            ("render", "رندر فريمات"),
            ("open_godot", "افتح مشروع جودوت"),
            ("godot_export", "إكسبورت جودوت"),
        ):
            ttk.Button(self.panel, text=label, style="TButton",
                       command=lambda k=key: self.open_action(k)).pack(fill="x", padx=12, pady=3)

        tk.Label(self.panel, text="مفيش أي أمر تاني متاح من هنا.", bg=PANEL, fg=MUTED,
                 font=FONT_META, anchor="e", wraplength=270).pack(fill="x", padx=12, pady=(12, 10))

    def toggle_tools(self):
        self._tools_visible = not self._tools_visible
        if self._tools_visible:
            self.panel.pack(side="left", fill="y")
            self.panel.pack_propagate(False)
            self.rescan()
        else:
            self.panel.pack_forget()

    # ------------------------------------------------------------------ lifecycle
    def _boot(self):
        if self.cfg.get("last_tools"):
            self.tools.update({k: v for k, v in self.cfg["last_tools"].items() if v})
        self.rescan(silent=True)
        if self.demo:
            self.set_conn("ok", "متصل")
            return
        if not config.is_configured(self.cfg):
            self.open_settings(first_run=True)
        else:
            self.check_conn()

    def _on_close(self):
        if self.job and self.job.running():
            if not messagebox.askyesno("غيث", "فيه شغل شغال. تحب تقفله وتقفل؟"):
                return
            self.job.stop()
        self.destroy()

    # ------------------------------------------------------------------- helpers
    def _now(self) -> str:
        return time.strftime("%H:%M")

    def _scroll(self):
        self.chat.see("end")

    def _append(self, text: str, tags=()):
        self.chat.configure(state="normal")
        self.chat.insert("end", text, tags)
        self.chat.configure(state="disabled")
        self._scroll()

    def _welcome(self):
        name = (self.cfg.get("name") or "").strip() or "ياسين"
        self._append("\n")
        self._append("أهلاً %s\n" % name, ("sys",))
        self._append("أنا غيث على جهازك. اسألني في أي حاجة، أو افتح لوحة الأدوات "
                     "لو عايز أشغّل بلندر أو جودوت.\n", ("sys",))

    def add_user(self, text):
        self._append("%s\n" % self._now(), ("you_meta",))
        self._append("%s\n" % shape(text), ("you",))

    def add_g(self, text):
        self._append("غيث · %s\n" % self._now(), ("g_meta",))
        self._append("%s\n" % shape(text), ("g",))

    def add_sys(self, text):
        self._append("%s\n" % shape(text), ("sys",))

    def add_err(self, text):
        self._append("%s\n" % shape(text), ("err",))

    def set_conn(self, state: str, text: str):
        colors = {"ok": OK, "bad": DANGER, "wait": WARN}
        self.dot.itemconfigure(self._dot, fill=colors.get(state, MUTED))
        self.lbl_conn.configure(text=text, fg=MUTED if state != "bad" else "#ffb4b4")

    def status(self, text: str):
        self.lbl_status.configure(text=text)

    # ------------------------------------------------------------------- network
    def check_conn(self):
        self.set_conn("wait", "بيتحقق…")

        def work():
            try:
                gw = gateway.Gateway(self.cfg.get("server"), self.cfg.get("client_key"))
                h = gw.health()
                self.q.put(("conn", "ok", "متصل" if h.get("ok") else "السيرفر رد بشكل غريب"))
            except Exception as e:
                self.q.put(("conn", "bad", str(e)[:60]))

        threading.Thread(target=work, daemon=True).start()

    def _on_return(self, event):
        if event.state & 0x0001:  # Shift
            return None
        self.send()
        return "break"

    def send(self):
        text = self.entry.get("1.0", "end").strip()
        if not text or self.busy:
            return
        self.entry.delete("1.0", "end")

        # طلب أداة؟ بنعرضه للتأكيد بدل ما يروح لغيث
        intent = router.detect(text, self.tools)
        if intent:
            action, params = intent
            self.add_user(text)
            self.open_action(action, params, from_chat=True)
            return

        self.add_user(text)
        self.history.append({"role": "user", "text": text})
        self._start_reply(text)

    def _start_reply(self, text):
        self.busy = True
        self.btn_send.configure(state="disabled")
        self.btn_stop.pack(side="right", padx=(0, 8))
        self._append("غيث · %s\n" % self._now(), ("g_meta",))
        self._stream_open = True
        self.cancel_evt = threading.Event()
        self.status("غيث بيكتب…")

        gw = gateway.Gateway(self.cfg.get("server"), self.cfg.get("client_key"))
        system = config.system_prompt(self.cfg)
        hist = self.history[-13:-1] if len(self.history) > 1 else []

        def on_delta(chunk):
            self.q.put(("delta", chunk))

        def work():
            try:
                reply = gw.chat(text, hist, system, on_delta, self.cancel_evt)
                self.q.put(("reply_done", reply, None))
            except gateway.Cancelled:
                self.q.put(("reply_done", "", "stopped"))
            except Exception as e:
                self.q.put(("reply_done", "", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _finish_reply(self, reply, err):
        self.busy = False
        self.btn_send.configure(state="normal")
        self.btn_stop.pack_forget()
        self.status("")
        if self._stream_open:
            self._append("\n")
            self._stream_open = False
        if err == "stopped":
            self.add_sys("اتوقف.")
            return
        if err:
            self.add_err(err)
            return
        if reply:
            self.history.append({"role": "assistant", "text": reply})

    # --------------------------------------------------------------------- pump
    def _pump(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "delta":
                    if not self._stream_open:
                        self._append("غيث · %s\n" % self._now(), ("g_meta",))
                        self._stream_open = True
                    self._append(shape(item[1]), ("g",))
                elif kind == "reply_done":
                    self._finish_reply(item[1], item[2])
                elif kind == "conn":
                    self.set_conn(item[1], item[2])
                elif kind == "test_result":
                    label = getattr(self, "_test_label", None)
                    if label is not None:
                        try:
                            label.configure(text=item[2], fg=OK if item[1] else "#ffb4b4")
                        except Exception:
                            pass
                elif kind == "job_line":
                    self._append(item[1] + "\n", ("out",))
                elif kind == "job_done":
                    self._job_done(item[1], item[2], item[3])
                elif kind == "tools":
                    self._apply_tools(item[1])
        except queue.Empty:
            pass
        self.after(50, self._pump)

    # -------------------------------------------------------------------- tools
    def rescan(self, silent=False):
        if not silent:
            self.status("بيدور على بلندر وجودوت…")

        def work():
            found = bridge.detect()
            self.q.put(("tools", found))

        threading.Thread(target=work, daemon=True).start()

    def _apply_tools(self, found):
        if found.get("blender") and not self.tools.get("blender"):
            self.tools["blender"] = found["blender"]
        if found.get("godot") and not self.tools.get("godot"):
            self.tools["godot"] = found["godot"]
        self._refresh_tool_labels()
        self.status("")
        if self._tools_visible and not self.tools.get("blender") and not self.tools.get("godot"):
            self.add_sys("مش لاقي بلندر ولا جودوت لوحدي. حدد مسارهم من لوحة الأدوات.")

    def _refresh_tool_labels(self):
        b = self.tools.get("blender")
        g = self.tools.get("godot")
        self.lbl_blender.configure(
            text="بلندر: " + (Path(b).name + "\n" + str(Path(b).parent) if b else "مش ملاقيه"),
            fg=TEXT if b else MUTED)
        self.lbl_godot.configure(
            text="جودوت: " + (Path(g).name + "\n" + str(Path(g).parent) if g else "مش ملاقيه"),
            fg=TEXT if g else MUTED)

    def pick_tool(self, which: str):
        title = "اختار blender.exe" if which == "blender" else "اختار Godot.exe"
        path = filedialog.askopenfilename(title=title, filetypes=[("برامج", "*.exe"), ("الكل", "*.*")])
        if not path:
            return
        self.tools[which] = path
        self._refresh_tool_labels()
        self.cfg["last_tools"] = {"blender": self.tools.get("blender", ""),
                                  "godot": self.tools.get("godot", "")}
        config.save(self.cfg)

    # ------------------------------------------------------------------- actions
    def open_action(self, action: str, params=None, from_chat=False):
        params = dict(params or {})
        if action in ("open_blend", "run_script", "render") and not self.tools.get("blender"):
            messagebox.showwarning("غيث", "مش لاقي بلندر. حدد مساره من لوحة الأدوات الأول.")
            return
        if action in ("open_godot", "godot_export") and not self.tools.get("godot"):
            messagebox.showwarning("غيث", "مش لاقي جودوت. حدد مساره من لوحة الأدوات الأول.")
            return
        if action == "render" and not params.get("out_dir") and params.get("blend"):
            params["out_dir"] = str(Path(params["blend"]).parent / "render")
        if action == "godot_export" and not params.get("out") and params.get("project"):
            proj = Path(params["project"])
            params["out"] = str((proj if proj.name else proj.parent) / (proj.name + ".exe"))

        dlg = tk.Toplevel(self)
        dlg.title("تأكيد الأمر")
        dlg.configure(bg=BG)
        dlg.geometry("720x420")
        dlg.transient(self)
        dlg.grab_set()

        tk.Label(dlg, text=bridge.ACTIONS[action], bg=BG, fg=TEXT, font=FONT_TITLE,
                 anchor="e").pack(fill="x", padx=16, pady=(14, 6))

        form = tk.Frame(dlg, bg=BG)
        form.pack(fill="x", padx=16)
        vars = {}

        def row(label, key, kind="file", exts=None, default=""):
            f = tk.Frame(form, bg=BG)
            f.pack(fill="x", pady=3)
            tk.Label(f, text=label, bg=BG, fg=MUTED, font=FONT_UI, width=14,
                     anchor="e").pack(side="right")
            v = tk.StringVar(value=default)
            vars[key] = v
            e = ttk.Entry(f, textvariable=v)
            e.pack(side="right", fill="x", expand=True, padx=6)
            if kind in ("file", "dir"):
                def browse():
                    if kind == "file":
                        p = filedialog.askopenfilename(parent=dlg, filetypes=exts or [("الكل", "*.*")])
                    else:
                        p = filedialog.askdirectory(parent=dlg)
                    if p:
                        v.set(p)
                ttk.Button(f, text="تحديد", style="Ghost.TButton", command=browse).pack(side="right")
            return v

        if action == "open_blend":
            row("ملف .blend", "blend", exts=[("بلندر", "*.blend")],
                default=params.get("blend", ""))
        elif action == "run_script":
            row("سكربت بايثون", "script", exts=[("بايثون", "*.py")],
                default=params.get("script", ""))
            row("ملف .blend (اختياري)", "blend", exts=[("بلندر", "*.blend")],
                default=params.get("blend", ""))
        elif action == "render":
            row("ملف .blend", "blend", exts=[("بلندر", "*.blend")],
                default=params.get("blend", ""))
            row("أول فريم", "start", kind="text", default=str(params.get("start", 1)))
            row("آخر فريم", "end", kind="text", default=str(params.get("end", 1)))
            row("مجلد النتيجة", "out_dir", kind="dir", default=params.get("out_dir", ""))
        elif action == "open_godot":
            row("مجلد المشروع", "project", kind="dir", default=params.get("project", ""))
        elif action == "godot_export":
            row("مجلد المشروع", "project", kind="dir", default=params.get("project", ""))
            row("اسم الـpreset", "preset", kind="text", default=params.get("preset", ""))
            row("ملف الناتج", "out", kind="text", default=params.get("out", ""))

        tk.Label(dlg, text="الأمر اللي هيتنفذ بالظبط:", bg=BG, fg=MUTED, font=FONT_META,
                 anchor="e").pack(fill="x", padx=16, pady=(12, 4))
        preview = tk.Text(dlg, height=6, bg="#0c1219", fg="#cfe3ff", font=FONT_MONO, bd=0,
                          highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8,
                          wrap="word")
        preview.pack(fill="both", expand=True, padx=16)
        preview.configure(state="disabled")

        warn = tk.Label(dlg, text="", bg=BG, fg=WARN, font=FONT_META, anchor="e", wraplength=660)
        warn.pack(fill="x", padx=16, pady=(6, 0))

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=16, pady=12)
        state = {"built": None}

        def refresh(*_):
            p = {k: v.get().strip() for k, v in vars.items()}
            try:
                built = bridge.build(action, p, self.tools)
            except bridge.BridgeError as e:
                state["built"] = None
                warn.configure(text=str(e), fg="#ffb4b4")
                preview.configure(state="normal")
                preview.delete("1.0", "end")
                preview.insert("1.0", "—")
                preview.configure(state="disabled")
                return
            state["built"] = built
            warn.configure(text="ده بيكتب ملفات وياخد وقت. اتأكد إن المشروع متحفظ."
                           if built["writes"] else "", fg=WARN)
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("1.0", built["preview"])
            preview.configure(state="disabled")

        for v in vars.values():
            v.trace_add("write", refresh)
        refresh()

        def go():
            built = state["built"]
            if not built:
                return
            dlg.destroy()
            self._run_built(action, built)

        ttk.Button(btns, text="تنفيذ", style="Accent.TButton", command=go).pack(side="right")
        ttk.Button(btns, text="إلغاء", style="Ghost.TButton", command=dlg.destroy).pack(
            side="right", padx=8)
        dlg.bind("<Escape>", lambda e: dlg.destroy())

    def _run_built(self, action: str, built: dict):
        if self.job and self.job.running():
            messagebox.showinfo("غيث", "فيه شغل شغال بالفعل. اقفله الأول.")
            return
        show_window = action in ("open_blend", "open_godot")
        self._append("%s\n" % self._now(), ("g_meta",))
        self._append("تشغيل: %s\n" % shape(built["label"]), ("g",))
        self._append(built["preview"] + "\n", ("cmd",))
        self._append("— المخرجات —\n", ("sys",))

        self.btn_stop.pack(side="right", padx=(0, 8))
        self.status("شغال: %s" % built["label"])

        job = jobs.Job(
            built["argv"], built["cwd"],
            on_line=lambda line: self.q.put(("job_line", line)),
            on_done=lambda code, stopped: self.q.put(("job_done", code, stopped, built["label"])),
            show_window=show_window,
        )
        try:
            job.start()
        except Exception as e:
            self.btn_stop.pack_forget()
            self.status("")
            self.add_err("مقدرتش أشغل الأمر: %s" % e)
            return
        self.job = job

    def _job_done(self, code, stopped, label):
        self.btn_stop.pack_forget()
        self.status("")
        if stopped:
            self.add_sys("اتوقف بأمر منك.")
        elif code == 0:
            self._append("خلص بنجاح.\n", ("ok",))
        else:
            self.add_err("خلص بكود خطأ %s." % code)

    def stop_all(self):
        if self.cancel_evt is not None:
            self.cancel_evt.set()
        if self.job and self.job.running():
            self.job.stop()

    # ------------------------------------------------------------------ settings
    def open_settings(self, first_run=False):
        dlg = tk.Toplevel(self)
        dlg.title("إعدادات غيث")
        dlg.configure(bg=BG)
        dlg.geometry("640x420" if not first_run else "640x460")
        dlg.transient(self)
        dlg.grab_set()

        head = ("مرحباً 👋\nمحتاج حاجتين بس عشان أشتغل: عنوان سيرفر غيث، ومفتاح غيث بتاعك.\n"
                "هيتخزنوا على الجهاز ده بس، ومش بيتبعتوا لأي حد."
                if first_run else "بيانات الاتصال")
        tk.Label(dlg, text=head, bg=BG, fg=TEXT if first_run else MUTED, font=FONT_UI,
                 justify="right", anchor="e", wraplength=600).pack(fill="x", padx=18, pady=(16, 10))

        form = tk.Frame(dlg, bg=BG)
        form.pack(fill="x", padx=18)

        def row(label, key, default="", show=None):
            f = tk.Frame(form, bg=BG)
            f.pack(fill="x", pady=5)
            tk.Label(f, text=label, bg=BG, fg=MUTED, font=FONT_UI, width=12,
                     anchor="e").pack(side="right")
            v = tk.StringVar(value=default)
            e = ttk.Entry(f, textvariable=v, show=show or "")
            e.pack(side="right", fill="x", expand=True, padx=8)
            return v

        v_server = row("عنوان السيرفر", "server", self.cfg.get("server") or config.DEFAULT_SERVER)
        v_key = row("مفتاح غيث", "key", secret.unprotect(self.cfg.get("client_key", "")))
        v_name = row("اسمك", "name", self.cfg.get("name", ""))

        hint = tk.Label(dlg, text="المفتاح بيبدأ بـghi. بتجيبه من صفحة /admin على نفس السيرفر.",
                        bg=BG, fg=MUTED, font=FONT_META, anchor="e", wraplength=600)
        hint.pack(fill="x", padx=18, pady=(6, 0))

        test = tk.Label(dlg, text="", bg=BG, fg=MUTED, font=FONT_UI, anchor="e", wraplength=600)
        test.pack(fill="x", padx=18, pady=(10, 0))

        def do_test():
            test.configure(text="بيجرب…", fg=MUTED)
            srv, key = v_server.get().strip(), v_key.get().strip()

            self._test_label = test

            def work():
                try:
                    gateway.Gateway(srv, key).health()
                    self.q.put(("conn", "ok", "متصل"))
                    self.q.put(("test_result", True, "السيرفر شغال ✓"))
                except Exception as e:
                    self.q.put(("test_result", False, str(e)))

            threading.Thread(target=work, daemon=True).start()

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=18, pady=16)

        def save():
            srv = v_server.get().strip().rstrip("/")
            key = v_key.get().strip()
            if not srv.startswith("http"):
                messagebox.showwarning("غيث", "عنوان السيرفر لازم يبدأ بـhttps://", parent=dlg)
                return
            self.cfg["server"] = srv
            self.cfg["client_key"] = secret.protect(key)
            self.cfg["name"] = v_name.get().strip()
            config.save(self.cfg)
            dlg.destroy()
            self.check_conn()
            if first_run:
                self.add_sys("تمام، الإعدادات اتحفظت. اكتب أي حاجة تبدأ بيها.")

        ttk.Button(btns, text="حفظ", style="Accent.TButton", command=save).pack(side="right")
        ttk.Button(btns, text="اختبر الاتصال", style="TButton", command=do_test).pack(
            side="right", padx=8)
        if not first_run:
            ttk.Button(btns, text="إلغاء", style="Ghost.TButton", command=dlg.destroy).pack(
                side="right")

    # ---------------------------------------------------------------------- demo
    def _demo_job(self):
        argv = ["cmd.exe", "/c", "for /l %i in (1,1,12) do @echo Rendering frame %i of 60"]
        self._run_built("render", {
            "argv": argv,
            "cwd": str(Path.home()),
            "label": "رندر تجريبي لأول 60 فريم",
            "writes": True,
            "preview": bridge.preview(argv, str(Path.home())),
        })

    def _fill_demo(self):
        self.toggle_tools()
        found = bridge.detect()
        self.tools = {
            "blender": found.get("blender") or r"C:\Users\Ahmed.amen\Desktop\Blender 4.2\blender.exe",
            "godot": found.get("godot") or r"C:\Users\Ahmed.amen\Desktop\Godot_v4.2-stable_win64.exe",
        }
        self._refresh_tool_labels()
        self.set_conn("ok", "متصل")
        self.add_user("عايز أرندر أول 60 فريم من مشروع المدرسة")
        self.add_g("تمام. الملف اسمه school.blend؟ افتح لوحة الأدوات واختار «رندر فريمات»، "
                   "وحط أول فريم 1 وآخر فريم 60. هعرضلك الأمر قبل ما يتنفذ.")
        self.add_user("افتح بلندر على C:\\Users\\Ahmed.amen\\Desktop\\school.blend")
        self.add_g("الأمر جاهز في لوحة الأدوات، اضغط تنفيذ بعد ما تشوف السطر.")
