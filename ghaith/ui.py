"""واجهة غيث ديسكتوب.

شكل هادي زي شات جيبيتي: سطح محايد، مساحة بيضا، شريط إدخال مدوّر في الآخر،
وقائمة أدوات على الجنب بتتقفل. كل الوظائف زي ما هي.
"""
from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from . import bridge, config, gateway, jobs, router

# ------------------------------------------------------------------ الهوية البصرية
BG = "#1c1d20"          # سطح الصفحة
SIDEBAR = "#151619"     # القائمة الجانبية
SURFACE = "#26282c"     # بلوك رسالة المستخدم / حقول الإدخال
SURFACE_2 = "#202225"
BORDER = "#303237"
TEXT = "#ececf1"
MUTED = "#9a9aa3"
DIM = "#6e6f78"
INVERT = "#ececf1"      # زرار الإرسال
INVERT_TEXT = "#1c1d20"
OK = "#22c55e"
WARN = "#e0a13c"
DANGER = "#e5676a"

FONT_UI = ("Segoe UI", 10)
FONT_UI_B = ("Segoe UI", 10, "bold")
FONT_MSG = ("Segoe UI", 11)
FONT_META = ("Segoe UI", 8)
FONT_MONO = ("Consolas", 9)
FONT_TITLE = ("Segoe UI", 12, "bold")

SHAPE = None


def shape(text: str) -> str:
    return SHAPE(text) if SHAPE else text


def hover(widget, normal, active, cursor="hand2"):
    widget.configure(cursor=cursor)
    widget.bind("<Enter>", lambda e: widget.configure(bg=active))
    widget.bind("<Leave>", lambda e: widget.configure(bg=normal))


def rounded(canvas, x1, y1, x2, y2, r, **kw):
    """مستطيل بحواف مدوّرة على Canvas."""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kw)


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
        self._tools_visible = True
        self._test_label = None
        self._margin = 60
        self._placeholder_on = False

        self.title("غيث %s" % config.VERSION)
        self.configure(bg=BG)
        self.geometry("1000x690+4+4" if demo else "1060x720+40+40")
        self.minsize(880, 560)
        self._icon()

        self._build_header()
        self._build_main()
        self._build_sidebar()
        self._build_composer()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(40, self._pump)
        self.after(80, self._boot)
        self.after(200, self._relayout)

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

    def _build_header(self):
        bar = tk.Frame(self, bg=BG, height=52)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        tk.Frame(self, bg=BORDER, height=1).pack(side="top", fill="x")

        right = tk.Frame(bar, bg=BG)
        right.pack(side="right", padx=22)
        tk.Label(right, text="غيث", bg=BG, fg=TEXT, font=FONT_TITLE).pack(side="right")
        self.dot = tk.Canvas(right, width=8, height=8, bg=BG, highlightthickness=0)
        self.dot.pack(side="right", padx=(10, 6), pady=(3, 0))
        self._dot = self.dot.create_oval(0, 0, 8, 8, fill=DIM, outline="")
        self.lbl_conn = tk.Label(right, text="بيتحقق…", bg=BG, fg=DIM, font=FONT_META)
        self.lbl_conn.pack(side="right")

        left = tk.Frame(bar, bg=BG)
        left.pack(side="left", padx=16)
        self.btn_menu = tk.Label(left, text="☰", bg=BG, fg=MUTED, font=("Segoe UI", 13))
        self.btn_menu.pack(side="left", padx=(0, 14))
        hover(self.btn_menu, BG, SURFACE)
        self.btn_menu.bind("<Button-1>", lambda e: self.toggle_tools())

        self.btn_settings = tk.Label(left, text="الإعدادات", bg=BG, fg=MUTED, font=FONT_UI)
        self.btn_settings.pack(side="left", padx=6)
        hover(self.btn_settings, BG, SURFACE)
        self.btn_settings.bind("<Button-1>", lambda e: self.open_settings())

    def _build_main(self):
        self.main = tk.Frame(self, bg=BG)
        self.main.pack(side="top", fill="both", expand=True)

        self.chat_wrap = tk.Frame(self.main, bg=BG)
        self.chat_wrap.pack(side="right", fill="both", expand=True)

        self.chat = tk.Text(
            self.chat_wrap, bg=BG, fg=TEXT, font=FONT_MSG, wrap="word", bd=0,
            highlightthickness=0, padx=0, pady=18, insertwidth=0,
            selectbackground="#3a3d44", cursor="arrow",
        )
        self.chat.pack(side="left", fill="both", expand=True)
        self.chat.configure(state="disabled")

        sb = tk.Scrollbar(self.chat_wrap, orient="vertical", command=self.chat.yview,
                          width=10, bd=0, highlightthickness=0, troughcolor=BG,
                          bg=SURFACE, activebackground=BORDER, relief="flat")
        sb.pack(side="right", fill="y")
        self.chat.configure(yscrollcommand=sb.set)

        self.chat.tag_configure("u_label", foreground=DIM, font=FONT_META,
                                justify="right", spacing1=22)
        self.chat.tag_configure("u_text", foreground=TEXT, background=SURFACE,
                                font=FONT_MSG, justify="right", lmargin1=60, lmargin2=60,
                                rmargin=60, spacing1=6, spacing2=6, spacing3=16)
        self.chat.tag_configure("g_label", foreground=DIM, font=FONT_META,
                                justify="right", spacing1=22)
        self.chat.tag_configure("g_text", foreground=TEXT, background=BG, font=FONT_MSG,
                                justify="right", lmargin1=60, lmargin2=60, rmargin=60,
                                spacing1=6, spacing2=6, spacing3=16)
        self.chat.tag_configure("sys", foreground=DIM, font=FONT_META, justify="right",
                                lmargin1=60, lmargin2=60, rmargin=60, spacing1=8, spacing3=8)
        self.chat.tag_configure("err", foreground="#ffb3b3", background="#2b1c1e",
                                font=FONT_MSG, justify="right", lmargin1=60, lmargin2=60,
                                rmargin=60, spacing1=6, spacing2=6, spacing3=16)
        self.chat.tag_configure("cmd", foreground="#d5d7dc", background=SURFACE_2,
                                font=FONT_MONO, justify="left", lmargin1=60, lmargin2=60,
                                rmargin=60, spacing1=8, spacing3=8)
        self.chat.tag_configure("out", foreground="#a9adb6", background="#17181b",
                                font=FONT_MONO, justify="left", lmargin1=60, lmargin2=60,
                                rmargin=60)
        self.chat.tag_configure("ok", foreground=OK, font=FONT_META, justify="right",
                                lmargin1=60, lmargin2=60, rmargin=60, spacing3=10)
        self.chat.bind("<Configure>", self._relayout)
        self._welcome()

    def _build_sidebar(self):
        self.panel = tk.Frame(self.main, bg=SIDEBAR, width=292)
        tk.Frame(self.panel, bg=BORDER, width=1).pack(side="right", fill="y")

        head = tk.Frame(self.panel, bg=SIDEBAR)
        head.pack(side="top", fill="x", padx=20, pady=(18, 6))
        tk.Label(head, text="الأدوات", bg=SIDEBAR, fg=TEXT, font=FONT_UI_B).pack(side="right")
        close = tk.Label(head, text="✕", bg=SIDEBAR, fg=DIM, font=("Segoe UI", 9))
        close.pack(side="left")
        hover(close, SIDEBAR, SURFACE)
        close.bind("<Button-1>", lambda e: self.toggle_tools())

        self.tool_rows = {}
        for key, label in (("blender", "بلندر"), ("godot", "جودوت")):
            row = tk.Frame(self.panel, bg=SIDEBAR)
            row.pack(fill="x", padx=20, pady=(10, 2))
            name = tk.Label(row, text=label, bg=SIDEBAR, fg=TEXT, font=FONT_UI)
            name.pack(anchor="e")
            path = tk.Label(row, text="بيتحقق…", bg=SIDEBAR, fg=DIM, font=FONT_META,
                            anchor="e", justify="right", wraplength=236)
            path.pack(anchor="e", fill="x")
            change = tk.Label(row, text="تغيير المسار", bg=SIDEBAR, fg=MUTED, font=FONT_META)
            change.pack(anchor="e", pady=(2, 0))
            hover(change, SIDEBAR, SURFACE)
            change.bind("<Button-1>", lambda e, k=key: self.pick_tool(k))
            self.tool_rows[key] = path

        tk.Frame(self.panel, bg=BORDER, height=1).pack(fill="x", padx=20, pady=14)

        tk.Label(self.panel, text="أوامر جاهزة", bg=SIDEBAR, fg=DIM, font=FONT_META,
                 anchor="e").pack(fill="x", padx=20)

        for key, label in (
            ("open_blend", "افتح ملف .blend"),
            ("run_script", "شغّل سكربت بايثون"),
            ("render", "رندر فريمات"),
            ("open_godot", "افتح مشروع جودوت"),
            ("godot_export", "إكسبورت جودوت"),
        ):
            item = tk.Label(self.panel, text=label, bg=SIDEBAR, fg=TEXT, font=FONT_UI,
                            anchor="e", padx=10, pady=7)
            item.pack(fill="x", padx=10, pady=1)
            hover(item, SIDEBAR, SURFACE)
            item.bind("<Button-1>", lambda e, k=key: self.open_action(k))

        tk.Label(self.panel, text="مفيش أي أمر تاني متاح من هنا.", bg=SIDEBAR, fg=DIM,
                 font=FONT_META, anchor="e", wraplength=252).pack(
            side="bottom", fill="x", padx=20, pady=16)
        self.panel.pack(side="left", fill="y", before=self.chat_wrap)

    def _build_composer(self):
        wrap = tk.Frame(self, bg=BG)
        wrap.pack(side="bottom", fill="x")
        self.composer = tk.Canvas(wrap, bg=BG, height=132, highlightthickness=0, bd=0)
        self.composer.pack(fill="x")
        self.composer.bind("<Configure>", lambda e: self._draw_composer())

        self.entry = tk.Text(self.composer, height=2, bg=SURFACE, fg=TEXT, font=FONT_MSG,
                             bd=0, highlightthickness=0, padx=14, pady=10, wrap="word",
                             insertbackground=TEXT, selectbackground="#3a3d44")
        self._entry_win = self.composer.create_window(10, 10, window=self.entry,
                                                      anchor="nw", width=200, height=44)
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<Shift-Return>", lambda e: None)
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)

        self._bar = None
        self._btn = None
        self._btn_glyph = None
        self.composer.bind("<Button-1>", self._composer_click)
        self._busy = False
        self.after(60, self._draw_composer)
        self.entry.focus_set()

    def _draw_composer(self):
        if not hasattr(self, "_entry_win"):
            return
        c = self.composer
        w = max(c.winfo_width(), 400)
        h = c.winfo_height()
        if h < 80:
            h = 126
        c.delete("bar")
        pad = 30
        y2 = h - 34
        y1 = y2 - 78
        x1, x2 = pad, w - pad
        rounded(c, x1, y1, x2, y2, 24, fill=SURFACE, outline=BORDER, tags="bar")
        # زرار الإرسال / الوقوف
        cx, cy, r = x1 + 30, (y1 + y2) // 2, 17
        fill = INVERT if not self._busy else "#3a3d44"
        c.delete("btn")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline="", tags="btn")
        if self._busy:
            c.create_rectangle(cx - 6, cy - 6, cx + 6, cy + 6, fill="#c9cbd1",
                               outline="", tags="btn")
        else:
            c.create_line(cx, cy + 7, cx, cy - 7, fill=INVERT_TEXT, width=2,
                          arrow="last", arrowshape=(7, 9, 4), tags="btn")
        # مساحة النص
        tx = cx + r + 14
        c.coords(self._entry_win, tx, y1 + 12)
        c.itemconfigure(self._entry_win, width=max(x2 - tx - 18, 120), height=52)
        c.create_text(w - pad, h - 14, text="Enter يبعت · Shift+Enter سطر جديد",
                      fill=DIM, font=FONT_META, anchor="e", tags="bar")

    def _composer_click(self, event):
        cx = 30 + 30
        h = self.composer.winfo_height() or 126
        cy = h - 34 - 39
        if abs(event.x - cx) <= 22 and abs(event.y - cy) <= 26:
            if self._busy or (self.job and self.job.running()):
                self.stop_all()
            else:
                self.send()

    def _focus_in(self, _event=None):
        if self._placeholder_on:
            self.entry.delete("1.0", "end")
            self.entry.configure(fg=TEXT)
            self._placeholder_on = False

    def _focus_out(self, _event=None):
        if not self.entry.get("1.0", "end").strip():
            self._show_placeholder()

    def _show_placeholder(self):
        self.entry.delete("1.0", "end")
        self.entry.insert("1.0", "اكتب رسالة…")
        self.entry.configure(fg=DIM)
        self._placeholder_on = True

    # ------------------------------------------------------------------ layout
    def _relayout(self, _event=None):
        w = self.chat.winfo_width() or 900
        margin = max(40, int((w - 760) / 2))
        if margin != self._margin:
            self._margin = margin
            for tag in ("u_text", "g_text", "sys", "err", "cmd", "out", "ok", "u_label", "g_label"):
                self.chat.tag_configure(tag, lmargin1=margin, lmargin2=margin, rmargin=margin)
        self._draw_composer()

    def toggle_tools(self):
        self._tools_visible = not self._tools_visible
        if self._tools_visible:
            self.panel.pack(side="left", fill="y", before=self.chat_wrap)
            self.rescan()
        else:
            self.panel.pack_forget()
        self.after(30, self._relayout)

    # ------------------------------------------------------------------ lifecycle
    def _boot(self):
        if self.cfg.get("last_tools"):
            self.tools.update({k: v for k, v in self.cfg["last_tools"].items() if v})
        self.rescan(silent=True)
        if self.demo:
            self.set_conn("ok", "متصل")
            return
        if not config.is_configured(self.cfg):
            bad = (self.cfg.get("client_key") or "").strip()
            if bad:
                self.add_sys("المفتاح اللي في الملف مش صالح (%d حرف، لازم يبدأ بـghi "
                             "ويكون %d حرف). الصق المفتاح الصح من الإعدادات."
                             % (len(bad), config.KEY_LEN))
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

    def _append(self, text: str, tags=()):
        self.chat.configure(state="normal")
        self.chat.insert("end", text, tags)
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _welcome(self):
        name = (self.cfg.get("name") or "").strip() or "ياسين"
        self._append("أهلاً %s\n" % name, ("g_label",))
        self._append("أنا غيث على جهازك. اسألني في أي حاجة، أو من القائمة اللي على الجنب "
                     "أقدر أشغّل بلندر وجودوت.\n", ("g_text",))

    def add_user(self, text):
        self._append("انت · %s\n" % self._now(), ("u_label",))
        self._append("%s\n" % shape(text), ("u_text",))

    def add_g(self, text):
        self._append("غيث · %s\n" % self._now(), ("g_label",))
        self._append("%s\n" % shape(text), ("g_text",))

    def add_sys(self, text):
        self._append("%s\n" % shape(text), ("sys",))

    def add_err(self, text):
        self._append("%s\n" % shape(text), ("err",))

    def set_conn(self, state: str, text: str):
        colors = {"ok": OK, "bad": DANGER, "wait": WARN}
        self.dot.itemconfigure(self._dot, fill=colors.get(state, DIM))
        self.lbl_conn.configure(text=text, fg=DIM)

    def status(self, text: str):
        self.lbl_conn.configure(text=text or "متصل")

    # ------------------------------------------------------------------- network
    def check_conn(self):
        self.set_conn("wait", "بيتحقق…")

        def work():
            gw = gateway.Gateway(self.cfg.get("server"), self.cfg.get("client_key"))
            try:
                h = gw.health()
                if not h.get("ok"):
                    self.q.put(("conn", "bad", "رد غريب"))
                    return
            except Exception as e:
                self.q.put(("conn", "bad", str(e)[:48]))
                return
            # فحص حقيقي للمفتاح: السيرفر بيرد على /health من غير مفتاح،
            # فمن غير النداء ده البرنامج بيقول "متصل" ومفتاحه غلط.
            try:
                gw.quick_check()
                self.q.put(("conn", "ok", "متصل"))
            except Exception as e:
                self.q.put(("conn", "bad", "المفتاح مش مقبول"))
                self.q.put(("sys_line",
                            "المفتاح مش مقبول (%s). الملف: %s · رد السيرفر: %s"
                            % (gw.describe_key(), config.used_config_path(), str(e)[:120])))

        threading.Thread(target=work, daemon=True).start()

    def _on_return(self, event):
        if event.state & 0x0001:
            return None
        self.send()
        return "break"

    def send(self):
        if self._placeholder_on:
            return
        text = self.entry.get("1.0", "end").strip()
        if not text or self.busy:
            return
        self.entry.delete("1.0", "end")

        intent = router.detect(text, self.tools)
        if intent:
            action, params = intent
            self.add_user(text)
            self.open_action(action, params, from_chat=True)
            return

        self.add_user(text)
        self.history.append({"role": "user", "text": text})
        self._start_reply(text)

    def _set_busy(self, busy: bool):
        self.busy = busy
        self._busy = busy
        self._draw_composer()

    def _start_reply(self, text):
        self._set_busy(True)
        self._append("غيث · %s\n" % self._now(), ("g_label",))
        self._stream_open = True
        self.cancel_evt = threading.Event()
        self.lbl_conn.configure(text="بيكتب…")

        gw = gateway.Gateway(self.cfg.get("server"), self.cfg.get("client_key"))
        system = config.system_prompt(self.cfg)
        hist = self.history[-13:-1] if len(self.history) > 1 else []

        def work():
            try:
                reply = gw.chat(text, hist, system, lambda c: self.q.put(("delta", c)),
                                self.cancel_evt)
                self.q.put(("reply_done", reply, None))
            except gateway.Cancelled:
                self.q.put(("reply_done", "", "stopped"))
            except Exception as e:
                self.q.put(("reply_done", "", str(e)))

        threading.Thread(target=work, daemon=True).start()

    def _finish_reply(self, reply, err):
        self._set_busy(False)
        self.lbl_conn.configure(text="متصل")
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
                        self._append("غيث · %s\n" % self._now(), ("g_label",))
                        self._stream_open = True
                    self._append(shape(item[1]), ("g_text",))
                elif kind == "reply_done":
                    self._finish_reply(item[1], item[2])
                elif kind == "conn":
                    self.set_conn(item[1], item[2])
                elif kind == "sys_line":
                    self.add_sys(item[1])
                elif kind == "test_result":
                    label = getattr(self, "_test_label", None)
                    if label is not None:
                        colour = MUTED if item[1] is None else (OK if item[1] else DANGER)
                        try:
                            label.configure(text=item[2], fg=colour)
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
        def work():
            self.q.put(("tools", bridge.detect()))

        threading.Thread(target=work, daemon=True).start()

    def _apply_tools(self, found):
        if found.get("blender") and not self.tools.get("blender"):
            self.tools["blender"] = found["blender"]
        if found.get("godot") and not self.tools.get("godot"):
            self.tools["godot"] = found["godot"]
        self._refresh_tool_labels()
        if self._tools_visible and not self.tools.get("blender") and not self.tools.get("godot"):
            self.add_sys("مش لاقي بلندر ولا جودوت لوحدي. حدد مسارهم من القائمة.")

    def _refresh_tool_labels(self):
        for key, widget in self.tool_rows.items():
            p = self.tools.get(key)
            if p:
                widget.configure(text="%s\n%s" % (Path(p).name, str(Path(p).parent)), fg=MUTED)
            else:
                widget.configure(text="مش ملاقيه", fg=DIM)

    def pick_tool(self, which: str):
        title = "اختار blender.exe" if which == "blender" else "اختار Godot.exe"
        path = filedialog.askopenfilename(title=title,
                                          filetypes=[("برامج", "*.exe"), ("الكل", "*.*")])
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
            messagebox.showwarning("غيث", "مش لاقي بلندر. حدد مساره من القائمة الأول.")
            return
        if action in ("open_godot", "godot_export") and not self.tools.get("godot"):
            messagebox.showwarning("غيث", "مش لاقي جودوت. حدد مساره من القائمة الأول.")
            return
        if action == "render" and not params.get("out_dir") and params.get("blend"):
            params["out_dir"] = str(Path(params["blend"]).parent / "render")
        if action == "godot_export" and not params.get("out") and params.get("project"):
            proj = Path(params["project"])
            params["out"] = str((proj if proj.name else proj.parent) / (proj.name + ".exe"))

        dlg = tk.Toplevel(self)
        dlg.title("تأكيد الأمر")
        dlg.configure(bg=BG)
        dlg.geometry("780x530")
        dlg.transient(self)
        dlg.grab_set()

        tk.Label(dlg, text=bridge.ACTIONS[action], bg=BG, fg=TEXT, font=FONT_TITLE,
                 anchor="e").pack(fill="x", padx=28, pady=(22, 2))
        tk.Label(dlg, text="هيتنفذ الأمر اللي تحت بالظبط. راجعه قبل ما تأكد.",
                 bg=BG, fg=DIM, font=FONT_META, anchor="e").pack(fill="x", padx=28)

        form = tk.Frame(dlg, bg=BG)
        form.pack(fill="x", padx=28, pady=(14, 0))
        vars = {}

        def row(label, key, kind="file", exts=None, default=""):
            f = tk.Frame(form, bg=BG)
            f.pack(fill="x", pady=4)
            tk.Label(f, text=label, bg=BG, fg=MUTED, font=FONT_UI, width=15,
                     anchor="e").pack(side="right")
            v = tk.StringVar(value=default)
            vars[key] = v
            e = tk.Entry(f, textvariable=v, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                         bd=0, highlightthickness=1, highlightbackground=BORDER,
                         highlightcolor=BORDER, font=FONT_UI)
            e.pack(side="right", fill="x", expand=True, padx=8, ipady=6)
            if kind in ("file", "dir"):
                def browse():
                    if kind == "file":
                        p = filedialog.askopenfilename(parent=dlg,
                                                       filetypes=exts or [("الكل", "*.*")])
                    else:
                        p = filedialog.askdirectory(parent=dlg)
                    if p:
                        v.set(p)
                b = tk.Label(f, text="تحديد", bg=BG, fg=MUTED, font=FONT_META)
                b.pack(side="right")
                hover(b, BG, SURFACE)
                b.bind("<Button-1>", lambda e: browse())
            return v

        if action == "open_blend":
            row("ملف .blend", "blend", exts=[("بلندر", "*.blend")], default=params.get("blend", ""))
        elif action == "run_script":
            row("سكربت بايثون", "script", exts=[("بايثون", "*.py")], default=params.get("script", ""))
            row("ملف .blend (اختياري)", "blend", exts=[("بلندر", "*.blend")],
                default=params.get("blend", ""))
        elif action == "render":
            row("ملف .blend", "blend", exts=[("بلندر", "*.blend")], default=params.get("blend", ""))
            row("أول فريم", "start", kind="text", default=str(params.get("start", 1)))
            row("آخر فريم", "end", kind="text", default=str(params.get("end", 1)))
            row("مجلد النتيجة", "out_dir", kind="dir", default=params.get("out_dir", ""))
        elif action == "open_godot":
            row("مجلد المشروع", "project", kind="dir", default=params.get("project", ""))
        elif action == "godot_export":
            row("مجلد المشروع", "project", kind="dir", default=params.get("project", ""))
            row("اسم الـpreset", "preset", kind="text", default=params.get("preset", ""))
            row("ملف الناتج", "out", kind="text", default=params.get("out", ""))

        tk.Label(dlg, text="الأمر", bg=BG, fg=DIM, font=FONT_META,
                 anchor="e").pack(fill="x", padx=28, pady=(14, 4))
        box = tk.Frame(dlg, bg=SURFACE_2)
        box.pack(fill="both", expand=True, padx=28)
        preview = tk.Text(box, height=6, bg=SURFACE_2, fg="#d5d7dc", font=FONT_MONO, bd=0,
                          highlightthickness=0, padx=14, pady=12, wrap="word")
        preview.pack(fill="both", expand=True)
        preview.configure(state="disabled")

        warn = tk.Label(dlg, text="", bg=BG, fg=WARN, font=FONT_META, anchor="e",
                        wraplength=700)
        warn.pack(fill="x", padx=28, pady=(8, 0))

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=28, pady=18)
        state = {"built": None}

        def refresh(*_):
            p = {k: v.get().strip() for k, v in vars.items()}
            try:
                built = bridge.build(action, p, self.tools)
            except bridge.BridgeError as e:
                state["built"] = None
                warn.configure(text=str(e), fg=DANGER)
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
            if not state["built"]:
                return
            built = state["built"]
            dlg.destroy()
            self._run_built(action, built)

        run_btn = tk.Button(btns, text="تنفيذ", bg=INVERT, fg=INVERT_TEXT, font=FONT_UI_B,
                            bd=0, highlightthickness=0, padx=22, pady=8,
                            activebackground="#d6d7dc", activeforeground=INVERT_TEXT,
                            command=go, cursor="hand2")
        run_btn.pack(side="right")
        cancel = tk.Label(btns, text="إلغاء", bg=BG, fg=MUTED, font=FONT_UI)
        cancel.pack(side="right", padx=16)
        hover(cancel, BG, SURFACE)
        cancel.bind("<Button-1>", lambda e: dlg.destroy())
        dlg.bind("<Escape>", lambda e: dlg.destroy())

    def _run_built(self, action: str, built: dict):
        if self.job and self.job.running():
            messagebox.showinfo("غيث", "فيه شغل شغال بالفعل. اقفله الأول.")
            return
        show_window = action in ("open_blend", "open_godot")
        self._append("غيث · %s\n" % self._now(), ("g_label",))
        self._append("تشغيل: %s\n" % shape(built["label"]), ("g_text",))
        self._append(built["preview"] + "\n", ("cmd",))
        self._append("— المخرجات —\n", ("sys",))

        self._set_busy(True)
        self.lbl_conn.configure(text="شغال…")

        job = jobs.Job(
            built["argv"], built["cwd"],
            on_line=lambda line: self.q.put(("job_line", line)),
            on_done=lambda code, stopped: self.q.put(("job_done", code, stopped, built["label"])),
            show_window=show_window,
        )
        try:
            job.start()
        except Exception as e:
            self._set_busy(False)
            self.lbl_conn.configure(text="متصل")
            self.add_err("مقدرتش أشغل الأمر: %s" % e)
            return
        self.job = job

    def _job_done(self, code, stopped, label):
        self._set_busy(False)
        self.lbl_conn.configure(text="متصل")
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
        dlg.geometry("680x500" if first_run else "680x460")
        dlg.transient(self)
        dlg.grab_set()

        head = ("محتاج حاجتين عشان أشتغل: عنوان سيرفر غيث، ومفتاح غيث بتاعك.\n"
                "هيتخزنوا على الجهاز ده بس، في ملف data\\config.json جنب البرنامج."
                if first_run else "بيانات الاتصال")
        tk.Label(dlg, text=head, bg=BG, fg=TEXT if first_run else MUTED, font=FONT_UI,
                 justify="right", anchor="e", wraplength=600).pack(fill="x", padx=28,
                                                                   pady=(22, 12))

        form = tk.Frame(dlg, bg=BG)
        form.pack(fill="x", padx=28)

        def row(label, key, default="", show=None):
            f = tk.Frame(form, bg=BG)
            f.pack(fill="x", pady=5)
            tk.Label(f, text=label, bg=BG, fg=MUTED, font=FONT_UI, width=13,
                     anchor="e").pack(side="right")
            v = tk.StringVar(value=default)
            e = tk.Entry(f, textvariable=v, show=show or "", bg=SURFACE, fg=TEXT,
                         insertbackground=TEXT, bd=0, highlightthickness=1,
                         highlightbackground=BORDER, highlightcolor=BORDER, font=FONT_UI)
            e.pack(side="right", fill="x", expand=True, padx=8, ipady=6)
            return v

        v_server = row("عنوان السيرفر", "server", self.cfg.get("server") or config.DEFAULT_SERVER)
        v_key = row("مفتاح غيث", "key", self.cfg.get("client_key", ""))
        v_name = row("اسمك", "name", self.cfg.get("name", ""))

        used = config.used_config_path()
        tail = (v_key.get().strip() or "")[-4:]
        info = tk.Label(
            dlg,
            text="المفتاح: ••••%s\nملف الإعدادات: %s" % (tail or "----", used),
            bg=BG, fg=DIM, font=FONT_META, anchor="e", justify="right", wraplength=600)
        info.pack(fill="x", padx=28, pady=(8, 0))

        test = tk.Label(dlg, text="", bg=BG, fg=MUTED, font=FONT_UI, anchor="e",
                        wraplength=600)
        test.pack(fill="x", padx=28, pady=(10, 0))

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=28, pady=18)

        def do_test():
            test.configure(text="بيجرب السيرفر…", fg=MUTED)
            srv, key = v_server.get().strip(), v_key.get().strip()
            self._test_label = test

            def work():
                gw = gateway.Gateway(srv, key)
                try:
                    gw.health()
                except Exception as e:
                    self.q.put(("conn", "bad", "السيرفر مش راد"))
                    self.q.put(("test_result", False, "السيرفر مش راد: %s" % e))
                    return
                self.q.put(("test_result", None, "السيرفر شغال · بيجرب المفتاح…"))
                try:
                    gw.quick_check()
                    self.q.put(("conn", "ok", "متصل"))
                    self.q.put(("test_result", True, "السيرفر شغال · المفتاح مقبول"))
                except Exception as e:
                    self.q.put(("conn", "bad", "المفتاح مش مقبول"))
                    self.q.put(("test_result", False,
                                "السيرفر شغال · المفتاح مش مقبول (%s): %s"
                                % (gw.describe_key(), str(e)[:120])))

            threading.Thread(target=work, daemon=True).start()

        def save():
            srv = v_server.get().strip().rstrip("/")
            key = v_key.get().strip()
            if not srv.startswith("http"):
                messagebox.showwarning("غيث", "عنوان السيرفر لازم يبدأ بـhttps://", parent=dlg)
                return
            if key and not config.key_ok(key):
                messagebox.showwarning(
                    "غيث",
                    "المفتاح لازم يبدأ بـghi ويكون %d حرف. اللي لصقته %d حرف."
                    % (config.KEY_LEN, len(key)), parent=dlg)
                return
            self.cfg["server"] = srv
            self.cfg["client_key"] = key
            self.cfg["name"] = v_name.get().strip()
            config.save(self.cfg)
            dlg.destroy()
            self.check_conn()
            if first_run:
                self.add_sys("تمام، الإعدادات اتحفظت.")

        save_btn = tk.Button(btns, text="حفظ", bg=INVERT, fg=INVERT_TEXT, font=FONT_UI_B,
                             bd=0, highlightthickness=0, padx=22, pady=8,
                             activebackground="#d6d7dc", command=save, cursor="hand2")
        save_btn.pack(side="right")
        tb = tk.Label(btns, text="اختبر المفتاح", bg=BG, fg=MUTED, font=FONT_UI)
        tb.pack(side="right", padx=16)
        hover(tb, BG, SURFACE)
        tb.bind("<Button-1>", lambda e: do_test())
        if not first_run:
            c = tk.Label(btns, text="إلغاء", bg=BG, fg=DIM, font=FONT_UI)
            c.pack(side="right", padx=8)
            hover(c, BG, SURFACE)
            c.bind("<Button-1>", lambda e: dlg.destroy())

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
        found = bridge.detect()
        self.tools = {
            "blender": found.get("blender") or r"C:\Users\Ahmed.amen\Desktop\Blender 4.2\blender.exe",
            "godot": found.get("godot") or r"C:\Users\Ahmed.amen\Desktop\Godot_v4.2-stable_win64.exe",
        }
        self._refresh_tool_labels()
        self.set_conn("ok", "متصل")
        self.add_user("عايز أرندر أول 60 فريم من مشروع المدرسة")
        self.add_g("تمام. افتح «رندر فريمات» من القائمة، وحدد ملف school.blend، وأول فريم 1 "
                   "وآخر فريم 60. هعرضلك الأمر قبل ما يتنفذ.")
        self.add_user("افتح بلندر على C:\\Users\\Ahmed.amen\\Desktop\\school.blend")
        self.add_g("الأمر جاهز، اضغط تنفيذ بعد ما تشوف السطر.")
