"""واجهة غيث ديسكتوب.

شكل هادي زي شات جيبيتي: سطح محايد، مساحة بيضا، شريط إدخال مدوّر في الآخر،
وقائمة أدوات على الجنب بتتقفل. كل الوظائف زي ما هي.
"""
from __future__ import annotations

import queue
import sys
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from . import bridge, config, gateway, godot, jobs, router, tools as toolset
from . import files as filesmod
from . import pc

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
                 demo_action: str = "", demo_run: bool = False,
                 demo_pc: str = "", demo_files: bool = False,
                 demo_tool: bool = False):
        super().__init__()
        self.cfg = cfg
        self.demo = demo
        self.demo_action = demo_action
        self.demo_run = demo_run
        self.demo_pc = demo_pc
        self.demo_files = demo_files
        demo_tool = demo_tool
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
        self.attachments = []
        self._img_refs = []
        self._action_stamps = []
        self._closing = False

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
        threading.Thread(target=self._hotkey_loop, daemon=True).start()
        self.after(40, self._pump)
        self.after(80, self._boot)
        self.after(200, self._relayout)

        if demo:
            self._fill_demo()
            if demo_run:
                self.after(1500, self._demo_job)
            if demo_pc:
                self.after(1400, lambda: self.open_pc(demo_pc))
            if demo_files:
                self.after(1400, lambda: self.open_file_action("replace", {
                    "path": str(Path.home() / "Desktop" / "notes.txt"),
                    "old": "الأحمر", "new": "الأزرق"}))
            if demo_tool:
                self.after(1400, lambda: self._on_tool_calls(gateway.ToolCalls([{
                    "id": "call_demo", "name": "screenshot", "args": {},
                    "thought_signature": ""}])))
            if demo_action == "godot_new":
                self.after(1300, lambda: self.open_godot_new({
                    "name": "لعبة القطة",
                    "template": "لاعب بيتحرك بالأسهم"}))
            elif demo_action:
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

        # زرار وقف أحمر ظاهر على طول
        self.btn_stop = tk.Label(left, text="\u25a0  وقّف", bg="#d64550", fg="#ffffff",
                                 font=FONT_UI, padx=12, pady=3, cursor="hand2")
        self.btn_stop.pack(side="left", padx=(16, 4))
        self.btn_stop.bind("<Button-1>", lambda e: self._stop_click())

    def _stop_click(self):
        self.stop_all()
        self.add_sys("وقفت كل حاجة. مفيش أي أمر هيتنفذ.")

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

    def _sb_wheel(self, event):
        try:
            self.sb_canvas.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass

    def _section(self, parent, title):
        tk.Label(parent, text=title, bg=SIDEBAR, fg=DIM, font=FONT_META,
                 anchor="e").pack(fill="x", padx=20, pady=(14, 2))

    def _row(self, parent, text, cmd):
        item = tk.Label(parent, text=text, bg=SIDEBAR, fg=TEXT, font=("Segoe UI", 9),
                        anchor="e", padx=10, pady=5)
        item.pack(fill="x", padx=10)
        hover(item, SIDEBAR, SURFACE)
        item.bind("<Button-1>", lambda e: cmd())
        item.bind("<MouseWheel>", self._sb_wheel)
        return item

    def _build_sidebar(self):
        self.panel = tk.Frame(self.main, bg=SIDEBAR, width=300)
        tk.Frame(self.panel, bg=BORDER, width=1).pack(side="right", fill="y")

        head = tk.Frame(self.panel, bg=SIDEBAR)
        head.pack(side="top", fill="x", padx=20, pady=(16, 4))
        tk.Label(head, text="الأدوات", bg=SIDEBAR, fg=TEXT, font=FONT_UI_B).pack(side="right")
        close = tk.Label(head, text="✕", bg=SIDEBAR, fg=DIM, font=("Segoe UI", 9))
        close.pack(side="left")
        hover(close, SIDEBAR, SURFACE)
        close.bind("<Button-1>", lambda e: self.toggle_tools())

        self.sb_canvas = tk.Canvas(self.panel, bg=SIDEBAR, highlightthickness=0, bd=0)
        self.sb_canvas.pack(side="top", fill="both", expand=True)
        inner = tk.Frame(self.sb_canvas, bg=SIDEBAR)
        win = self.sb_canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: self.sb_canvas.configure(scrollregion=self.sb_canvas.bbox("all")))
        self.sb_canvas.bind("<Configure>",
                            lambda e: self.sb_canvas.itemconfigure(win, width=e.width))
        self.sb_canvas.bind("<MouseWheel>", self._sb_wheel)
        inner.bind("<MouseWheel>", self._sb_wheel)

        self.tool_rows = {}
        for key, label in (("blender", "بلندر"), ("godot", "جودوت")):
            row = tk.Frame(inner, bg=SIDEBAR)
            row.pack(fill="x", padx=20, pady=(8, 0))
            tk.Label(row, text=label, bg=SIDEBAR, fg=TEXT, font=("Segoe UI", 9)).pack(anchor="e")
            path = tk.Label(row, text="بيتحقق…", bg=SIDEBAR, fg=DIM, font=FONT_META,
                            anchor="e", justify="right", wraplength=240)
            path.pack(anchor="e", fill="x")
            change = tk.Label(row, text="تغيير المسار", bg=SIDEBAR, fg=MUTED, font=FONT_META)
            change.pack(anchor="e")
            hover(change, SIDEBAR, SURFACE)
            change.bind("<Button-1>", lambda e, k=key: self.pick_tool(k))
            self.tool_rows[key] = path

        self._section(inner, "أوامر بلندر وجودوت")
        for key, label in (
            ("open_blend", "افتح ملف .blend"),
            ("run_script", "شغّل سكربت بايثون"),
            ("render", "رندر فريمات"),
            ("godot_new", "مشروع جودوت جديد"),
            ("godot_add", "أضف مشهد أو سكربت"),
            ("open_godot", "افتح مشروع جودوت"),
            ("godot_export", "إكسبورت جودوت"),
        ):
            self._row(inner, label, lambda k=key: self.open_action(k))

        self._section(inner, "الكمبيوتر")
        for key, label in (
            ("move", "حرّك الماوس"),
            ("click", "دوس كليك"),
            ("type", "اكتب نص"),
            ("keys", "اضغط زراير"),
            ("shot", "صورة للشاشة"),
            ("open", "افتح ملف أو برنامج"),
        ):
            self._row(inner, label, lambda k=key: self.open_pc(k))

        self._section(inner, "الملفات")
        for key, label in (
            ("read", "اقرا ملف"),
            ("write", "اكتب ملف"),
            ("replace", "استبدل نص"),
            ("mkdir", "اعمل فولدر"),
            ("list", "اعرض فولدر"),
        ):
            self._row(inner, label, lambda k=key: self.open_file_action(k))

        tk.Label(inner, text="كل حركة بتتسجل هنا، ومفيش حاجة برّا مجلداتك.",
                 bg=SIDEBAR, fg=DIM, font=FONT_META, anchor="e", wraplength=250).pack(
            fill="x", padx=20, pady=16)
        self.panel.pack(side="left", fill="y", before=self.chat_wrap)

    def _build_composer(self):
        wrap = tk.Frame(self, bg=BG)
        wrap.pack(side="bottom", fill="x")
        self.attach_bar = tk.Frame(wrap, bg=BG)
        self.lbl_attach = tk.Label(self.attach_bar, text="", bg=BG, fg=MUTED,
                                   font=FONT_META, anchor="e")
        self.lbl_attach.pack(side="right", padx=34, pady=(6, 0))
        self.lbl_attach.bind("<Button-1>", self.clear_attachments)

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
        fill = INVERT if not self._busy else "#d64550"
        c.delete("btn")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline="", tags="btn")
        if self._busy:
            c.create_rectangle(cx - 6, cy - 6, cx + 6, cy + 6, fill="#c9cbd1",
                               outline="", tags="btn")
        else:
            c.create_line(cx, cy + 7, cx, cy - 7, fill=INVERT_TEXT, width=2,
                          arrow="last", arrowshape=(7, 9, 4), tags="btn")
        # زرار الإرفاق على اليمين
        ax = x2 - 30
        c.create_oval(ax - r, cy - r, ax + r, cy + r, fill=SURFACE_2, outline=BORDER, tags="btn")
        c.create_text(ax, cy - 1, text="+", fill=TEXT, font=("Segoe UI", 14), tags="btn")
        # مساحة النص
        tx = cx + r + 14
        c.coords(self._entry_win, tx, y1 + 12)
        c.itemconfigure(self._entry_win, width=max(x2 - tx - (2 * r + 26), 120), height=52)
        c.create_text(w - pad, h - 14, text="Enter يبعت · Shift+Enter سطر جديد",
                      fill=DIM, font=FONT_META, anchor="e", tags="bar")

    def _composer_click(self, event):
        h = self.composer.winfo_height() or 126
        cy = h - 34 - 39
        cx = 30 + 30
        w = self.composer.winfo_width() or 600
        ax = (w - 30) - 30
        if abs(event.x - cx) <= 22 and abs(event.y - cy) <= 26:
            if self._busy or (self.job and self.job.running()):
                self.stop_all()
            else:
                self.send()
            return
        if abs(event.x - ax) <= 22 and abs(event.y - cy) <= 26:
            self.attach_files()

    def _focus_in(self, _event=None):
        if self._placeholder_on:
            self.entry.delete("1.0", "end")
            self.entry.configure(fg=TEXT)
            self._placeholder_on = False
        self.attachments = []
        self._img_refs = []
        self._action_stamps = []
        self._closing = False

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
                self.add_sys("المفتاح اللي في الملف مش صالح (%d حرف، لازم يبدأ بـghi). "
                             "الصق المفتاح الصح من الإعدادات." % len(bad))
            self.open_settings(first_run=True)
        else:
            self.check_conn()

    def _on_close(self):
        self._closing = True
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
        if (not text and not self.attachments) or self.busy:
            return
        self.entry.delete("1.0", "end")
        payload = text
        image = None
        if self.attachments:
            extra = self._attachment_payload()
            for a in self.attachments:
                if a["kind"] == "image":
                    self.show_image(a["path"], "الصورة اللي بعتّها: %s" % a["name"])
                    if image is None:
                        try:
                            image = gateway.Gateway.image_payload(a["path"])
                        except Exception as e:
                            self.add_err(str(e))
            payload = (text + "\n\n" if text else "") + extra
            self.attachments = []
            self._refresh_attach_bar()
        text = payload

        intent = router.detect(text, self.tools, self.cfg)
        if intent:
            self.add_user(text)
            self._route_intent(intent)
            return

        self.add_user(text if len(text) < 1200 else text[:1200] + " …")
        self.history.append({"role": "user", "text": text})
        self._start_reply(text, image=image)

    def _route_intent(self, intent):
        """ينفّذ اختيار الموجّه: يعرض في الشات الأمر اللي فهمه، وبعدين يفتح التأكيد."""
        label = intent.get("label") or intent.get("action") or intent.get("which") or ""
        note = intent.get("note") or ""
        params = intent.get("params") or {}
        shown = params.get("path") or params.get("blend") or params.get("project") \
            or params.get("script") or params.get("combo") or ""
        line = "فهمت إنك عايز: %s" % label
        if shown:
            line += " — %s" % shown
        if note:
            line += "\n(%s)" % note
        self.add_sys(line)
        kind = intent.get("kind")
        try:
            if kind == "pc":
                self.open_pc(intent["which"], params)
            elif kind == "files":
                self.open_file_action(intent["which"], params)
            else:
                self.open_action(intent["action"], params, from_chat=True)
        except Exception as e:
            self.add_err("مقدرتش أجهّز الأمر: %s" % e)

    # ------------------------------------------------------- تنفيذ أدوات الموديل
    def _on_tool_calls(self, calls):
        self._set_busy(False)
        self.lbl_conn.configure(text="متصل")
        if self._stream_open:
            self._append("\n")
            self._stream_open = False
        if not calls or not calls.calls:
            self.add_err("الموديل طلب أداة مش مفهومة.")
            return
        call = calls.calls[0]
        name = call.get("name", "")
        args = call.get("args") or {}
        label = toolset.LABELS.get(name, name)
        line = "غيث عايز ينفّذ على جهازك: %s" % label
        det = toolset.summary(name, args)
        if det:
            line += " — %s" % det
        self.add_sys(line)
        if name not in toolset.BY_NAME:
            self.add_err("الأداة دي مش معروفة هنا: %s" % name)
            self._send_tool_result(call, {"ok": False, "error": "unknown tool"})
            return
        self._tool_confirm(call)

    def _tool_confirm(self, call):
        name = call.get("name", "")
        args = call.get("args") or {}
        dlg = tk.Toplevel(self)
        dlg.title("تأكيد أمر من غيث")
        dlg.configure(bg=BG)
        dlg.geometry("760x520")
        dlg.transient(self)
        dlg.grab_set()

        tk.Label(dlg, text=toolset.LABELS.get(name, name), bg=BG, fg=TEXT,
                 font=FONT_TITLE, anchor="e").pack(fill="x", padx=26, pady=(20, 2))
        tk.Label(dlg, text="الموديل طلب الأمر ده على جهازك. راجعه قبل ما تأكد.",
                 bg=BG, fg=DIM, font=FONT_META, anchor="e",
                 wraplength=700).pack(fill="x", padx=26)

        box = tk.Frame(dlg, bg=SURFACE_2)
        box.pack(fill="both", expand=True, padx=26, pady=(12, 0))
        body = tk.Text(box, height=12, bg=SURFACE_2, fg="#d5d7dc", font=FONT_MONO,
                       bd=0, highlightthickness=0, padx=14, pady=12, wrap="word")
        body.pack(fill="both", expand=True)
        pretty = "\n".join("%s = %s" % (k, v) for k, v in args.items()) or "(مفيش بنود)"
        body.insert("1.0", pretty)
        body.configure(state="disabled")

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=26, pady=16)

        def go():
            dlg.destroy()
            self._run_tool(call)

        def skip():
            dlg.destroy()
            self.add_sys("رفضت الأمر، ومفيش حاجة اتنفذت.")
            self._send_tool_result(call, {"ok": False, "error": "المستخدم رفض التنفيذ"})

        run_btn = tk.Button(btns, text="تنفيذ", bg=INVERT, fg=INVERT_TEXT, font=FONT_UI_B,
                            bd=0, highlightthickness=0, padx=22, pady=8,
                            activebackground="#d6d7dc", activeforeground=INVERT_TEXT,
                            command=go, cursor="hand2")
        run_btn.pack(side="right")
        cancel = tk.Label(btns, text="إلغاء", bg=BG, fg=MUTED, font=FONT_UI)
        cancel.pack(side="right", padx=16)
        hover(cancel, BG, SURFACE)
        cancel.bind("<Button-1>", lambda e: skip())
        dlg.bind("<Escape>", lambda e: skip())

    def _run_tool(self, call):
        self._set_busy(True)
        self.lbl_conn.configure(text="شغال…")

        def work():
            try:
                result = self._exec_tool(call.get("name", ""), call.get("args") or {})
            except Exception as e:
                result = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
            self.q.put(("tool_done", call, result))

        threading.Thread(target=work, daemon=True).start()

    def _send_tool_result(self, call, result):
        payload = {"id": call.get("id", ""), "name": call.get("name", ""),
                   "args": call.get("args") or {},
                   "thought_signature": call.get("thought_signature", ""),
                   "result": result}
        self._start_reply("", tool_results=[payload])

    def _exec_tool(self, name, args):
        """تنفيذ الأداة على الجهاز. بيرجع dict فيه ok و output."""
        a = dict(args or {})
        if name == "screenshot":
            if not self._cap_check():
                return {"ok": False, "error": "اتلغى"}
            path = str(config.data_dir() / ("shot-%s.png" % time.strftime("%H%M%S")))
            info = pc.grab_screen(path)
            self.show_image(path, "صورة الشاشة (%dx%d)" % (info["width"], info["height"]))
            self._log("صورة شاشة اتحفظت: %s" % path)
            return {"ok": True, "output": "screenshot %dx%d shown in chat"
                    % (info["width"], info["height"])}
        if name == "mouse_move":
            if not self._cap_check():
                return {"ok": False, "error": "اتلغى"}
            px, py = pc.move(int(a.get("x", 0)), int(a.get("y", 0)))
            self._log("الماوس اتحرك لـ (%d, %d)" % (px, py))
            return {"ok": True, "output": "pointer at %d,%d" % (px, py)}
        if name == "mouse_click":
            if not self._cap_check():
                return {"ok": False, "error": "اتلغى"}
            btn = "right" if str(a.get("button", "left")) == "right" else "left"
            double = bool(a.get("double"))
            pc.click(btn, double)
            self._log("كليك %s %s" % (btn, "مرتين" if double else "مرة"))
            return {"ok": True, "output": "clicked %s%s" % (btn, " twice" if double else "")}
        if name == "type_text":
            if not self._cap_check():
                return {"ok": False, "error": "اتلغى"}
            n = pc.type_text(str(a.get("text", "")))
            self._log("كتب %d حرف" % n)
            return {"ok": True, "output": "typed %d characters" % n}
        if name == "press_keys":
            if not self._cap_check():
                return {"ok": False, "error": "اتلغى"}
            pc.press_keys(str(a.get("combo", "")))
            self._log("ضغط %s" % a.get("combo", ""))
            return {"ok": True, "output": "pressed %s" % a.get("combo", "")}
        if name == "open_path":
            pc.open_path(str(a.get("path", "")))
            self._log("فتح: %s" % a.get("path", ""))
            return {"ok": True, "output": "opened %s" % a.get("path", "")}
        if name == "read_file":
            d = filesmod.read_text(str(a.get("path", "")), self.cfg)
            self.add_sys("محتوى %s:" % Path(d["path"]).name)
            self._append(d["text"][:20000] + "\n", ("cmd",))
            self._log("قرا الملف %s (%d بايت)" % (d["path"], d["size"]))
            return {"ok": True, "output": d["text"][:6000]}
        if name == "write_file":
            info = filesmod.write_text(str(a.get("path", "")), str(a.get("content", "")),
                                       self.cfg)
            self._log("كتب الملف %s (%d بايت)" % (info["path"], info["bytes"]))
            return {"ok": True, "output": "wrote %d bytes to %s"
                    % (info["bytes"], info["path"])}
        if name == "replace_text":
            info = filesmod.replace_text(str(a.get("path", "")), str(a.get("old", "")),
                                         str(a.get("new", "")), self.cfg)
            self._log("استبدل %d مرة في %s" % (info["count"], Path(info["path"]).name))
            return {"ok": True, "output": "replaced %d occurrence(s)" % info["count"]}
        if name == "make_dir":
            info = filesmod.make_dir(str(a.get("path", "")), self.cfg)
            self._log("عمل فولدر %s" % info["path"])
            return {"ok": True, "output": "created %s" % info["path"]}
        if name == "list_dir":
            d = filesmod.list_dir(str(a.get("path", "")), self.cfg)
            names = [("[dir] " if it["dir"] else "") + it["name"] for it in d["items"][:60]]
            self.add_sys("محتوى %s:" % d["path"])
            for n in names:
                self._append(n + "\n", ("out",))
            self._log("عرض فولدر %s (%d عنصر)" % (d["path"], d["count"]))
            return {"ok": True, "output": "\n".join(names)[:4000], "count": d["count"]}
        if name == "godot_new":
            tpl = str(a.get("template") or "2d")
            info = godot.new_project(self.cfg, str(a.get("dir") or ""),
                                     str(a.get("name") or ""), tpl)
            self.add_sys("المشروع اتعمل: %s" % info["dir"])
            for f in info["tree"]:
                self._append("  %s\n" % f, ("out",))
            self._log("عمل مشروع جودوت «%s» (%d ملف)" % (info["name"], len(info["files"])))
            out = "project created at %s\nfiles: %s" % (info["dir"], ", ".join(info["tree"]))
            if self.tools.get("godot"):
                try:
                    built = bridge.build("open_godot", {"project": info["dir"]}, self.tools)
                    proc = subprocess.Popen(built["argv"], cwd=built.get("cwd") or None)
                    out += "\nopened in Godot (pid %d)" % proc.pid
                except Exception as e:
                    out += "\ncould not open Godot: %s" % e
            return {"ok": True, "output": out}
        if name == "godot_add":
            kind = str(a.get("kind") or "scene")
            if kind == "script":
                info = godot.add_script(self.cfg, str(a.get("project") or ""),
                                        str(a.get("name") or ""))
            else:
                info = godot.add_scene(self.cfg, str(a.get("project") or ""),
                                       str(a.get("name") or ""))
            self.add_sys("اتضاف: %s" % info["path"])
            self._log("ضاف %s في مشروع جودوت" % Path(info["path"]).name)
            return {"ok": True, "output": "created %s" % info["path"]}
        if name in ("open_godot", "open_blend", "render_frames", "run_blender_script"):
            action = {"open_godot": "open_godot", "open_blend": "open_blend",
                      "render_frames": "render",
                      "run_blender_script": "run_script"}[name]
            params = {"project": a.get("project"), "blend": a.get("blend"),
                      "script": a.get("script"), "start": a.get("start", 1),
                      "end": a.get("end", 1)}
            params = {k: v for k, v in params.items() if v not in (None, "")}
            built = bridge.build(action, params, self.tools)
            proc = subprocess.Popen(built["argv"], cwd=built.get("cwd") or None,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self._log("شغّل: %s" % built["label"])
            return {"ok": True, "output": "started (pid %d): %s"
                    % (proc.pid, built["label"])}
        return {"ok": False, "error": "الأداة مش معروفة: %s" % name}

    def _set_busy(self, busy: bool):
        self.busy = busy
        self._busy = busy
        self._draw_composer()

    def _start_reply(self, text, image=None, tool_results=None):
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
                                self.cancel_evt, image=image,
                                tools=toolset.TOOLS, tool_results=tool_results)
                if isinstance(reply, gateway.ToolCalls):
                    self.q.put(("tool_call", reply))
                else:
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
                elif kind == "tool_call":
                    self._on_tool_calls(item[1])
                elif kind == "reply_done":
                    self._finish_reply(item[1], item[2])
                elif kind == "conn":
                    self.set_conn(item[1], item[2])
                elif kind == "hotkey":
                    self.stop_all()
                    self.add_sys("وقفت كل حاجة بالاختصار Ctrl+Alt+Q.")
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
                elif kind == "tool_done":
                    call, result = item[1], item[2]
                    self._set_busy(False)
                    self.lbl_conn.configure(text="متصل")
                    if result.get("ok"):
                        self._log("خلص: %s" % str(result.get("output", ""))[:200])
                    else:
                        self.add_err("مقدرتش أنفّذ: %s" % result.get("error", ""))
                    self._send_tool_result(call, result)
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

    # ------------------------------------------------------- حوار عام للأوامر
    def _dialog(self, title, subtitle, fields, preview_fn, run_fn):
        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.configure(bg=BG)
        dlg.geometry("780x560")
        dlg.transient(self)
        dlg.grab_set()

        tk.Label(dlg, text=title, bg=BG, fg=TEXT, font=FONT_TITLE,
                 anchor="e").pack(fill="x", padx=26, pady=(20, 2))
        tk.Label(dlg, text=subtitle, bg=BG, fg=DIM, font=FONT_META, anchor="e",
                 wraplength=720, justify="right").pack(fill="x", padx=26)

        form = tk.Frame(dlg, bg=BG)
        form.pack(fill="x", padx=26, pady=(12, 0))
        vars = {}
        multis = {}

        for f in fields:
            kind = f.get("kind", "text")
            row = tk.Frame(form, bg=BG)
            row.pack(fill="x", pady=4)
            tk.Label(row, text=f["label"], bg=BG, fg=MUTED, font=FONT_UI, width=14,
                     anchor="e").pack(side="right")
            if kind == "choice":
                v = tk.StringVar(value=f.get("default") or f["choices"][0])
                box = tk.OptionMenu(row, v, *f["choices"])
                box.configure(bg=SURFACE, fg=TEXT, activebackground=SURFACE, bd=0,
                              highlightthickness=0, font=FONT_UI)
                box["menu"].configure(bg=SURFACE, fg=TEXT, font=FONT_UI)
                box.pack(side="right", padx=8)
                vars[f["key"]] = v
                continue
            if kind == "multiline":
                txt = tk.Text(row, height=f.get("height", 8), bg=SURFACE, fg=TEXT,
                              font=FONT_MONO if f.get("mono") else FONT_UI, bd=0,
                              highlightthickness=1, highlightbackground=BORDER,
                              padx=10, pady=8, wrap="word", insertbackground=TEXT)
                txt.pack(side="right", fill="x", expand=True, padx=8)
                if f.get("default"):
                    txt.insert("1.0", f["default"])
                multis[f["key"]] = txt
                continue
            v = tk.StringVar(value=str(f.get("default", "")))
            vars[f["key"]] = v
            ent = tk.Entry(row, textvariable=v, bg=SURFACE, fg=TEXT, insertbackground=TEXT,
                           bd=0, highlightthickness=1, highlightbackground=BORDER,
                           highlightcolor=BORDER, font=FONT_UI)
            ent.pack(side="right", fill="x", expand=True, padx=8, ipady=6)
            if kind in ("file", "dir", "save"):
                def browse(var=v, k=kind, exts=f.get("exts")):
                    if k == "dir":
                        p = filedialog.askdirectory(parent=dlg)
                    elif k == "save":
                        p = filedialog.asksaveasfilename(parent=dlg, filetypes=exts or [("الكل", "*.*")])
                    else:
                        p = filedialog.askopenfilename(parent=dlg, filetypes=exts or [("الكل", "*.*")])
                    if p:
                        var.set(p)
                b = tk.Label(row, text="تحديد", bg=BG, fg=MUTED, font=FONT_META)
                b.pack(side="right")
                hover(b, BG, SURFACE)
                b.bind("<Button-1>", lambda e, fn=browse: fn())

        tk.Label(dlg, text="اللي هيحصل بالظبط", bg=BG, fg=DIM, font=FONT_META,
                 anchor="e").pack(fill="x", padx=26, pady=(12, 4))
        box = tk.Frame(dlg, bg=SURFACE_2)
        box.pack(fill="both", expand=True, padx=26)
        preview = tk.Text(box, height=7, bg=SURFACE_2, fg="#d5d7dc", font=FONT_MONO, bd=0,
                          highlightthickness=0, padx=12, pady=10, wrap="word")
        preview.pack(fill="both", expand=True)
        preview.configure(state="disabled")

        warn = tk.Label(dlg, text="", bg=BG, fg=WARN, font=FONT_META, anchor="e",
                        wraplength=720, justify="right")
        warn.pack(fill="x", padx=26, pady=(6, 0))

        state = {"ok": False, "values": {}}

        def values():
            out = {k: v.get().strip() for k, v in vars.items()}
            for k, t in multis.items():
                out[k] = t.get("1.0", "end").rstrip("\n")
            return out

        def refresh(*_):
            vals = values()
            try:
                text, ok, message = preview_fn(vals)
            except Exception as e:
                text, ok, message = "—", False, str(e)
            state["ok"] = ok
            state["values"] = vals
            warn.configure(text=message or "", fg=(WARN if ok else DANGER))
            preview.configure(state="normal")
            preview.delete("1.0", "end")
            preview.insert("1.0", text)
            preview.configure(state="disabled")

        for v in vars.values():
            v.trace_add("write", refresh)
        for t in multis.values():
            t.bind("<KeyRelease>", refresh)
        refresh()

        btns = tk.Frame(dlg, bg=BG)
        btns.pack(fill="x", padx=26, pady=16)

        def go():
            if not state["ok"]:
                return
            vals = state["values"]
            dlg.destroy()
            try:
                run_fn(vals)
            except Exception as e:
                self.add_err(str(e))

        run_btn = tk.Button(btns, text="تنفيذ", bg=INVERT, fg=INVERT_TEXT, font=FONT_UI_B,
                            bd=0, highlightthickness=0, padx=22, pady=8,
                            activebackground="#d6d7dc", command=go, cursor="hand2")
        run_btn.pack(side="right")
        cancel = tk.Label(btns, text="إلغاء", bg=BG, fg=MUTED, font=FONT_UI)
        cancel.pack(side="right", padx=16)
        hover(cancel, BG, SURFACE)
        cancel.bind("<Button-1>", lambda e: dlg.destroy())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        return dlg

    # ------------------------------------------------------------ سجل الحركات
    def _log(self, text):
        self.add_sys("• " + text)

    def _cap_check(self) -> bool:
        """أقصى عدد حركات متتالية من غير تأكيد جديد."""
        now = time.time()
        self._action_stamps = [t for t in self._action_stamps if now - t < 60]
        if len(self._action_stamps) >= 10:
            if not messagebox.askyesno(
                    "غيث",
                    "عملت %d حركة على الجهاز في آخر دقيقة. تكمل؟" % len(self._action_stamps)):
                return False
            self._action_stamps = []
        self._action_stamps.append(now)
        return True

    # --------------------------------------------------------- حركات الكمبيوتر
    def open_pc(self, which: str, preset: dict = None):
        preset = preset or {}
        if not pc.IS_WINDOWS:
            messagebox.showwarning("غيث", "التحكم في الكمبيوتر بيشتغل على ويندوز بس.")
            return

        if which == "move":
            def preview(v):
                try:
                    x, y = int(v["x"]), int(v["y"])
                except Exception:
                    return "—", False, "الإحداثيات لازم أرقام."
                w, h = pc.screen_size()
                return ("هينقل مؤشر الماوس لـ (%d, %d)\nالشاشة عندك %dx%d" % (x, y, w, h),
                        True, "بعد كده هتقدر تدوس كليك من القايمة.")

            def run(v):
                if not self._cap_check():
                    return
                px, py = pc.move(int(v["x"]), int(v["y"]))
                self._log("الماوس اتحرك لـ (%d, %d)" % (px, py))

            self._dialog("حرّك الماوس", "اكتب مكان المؤشر على الشاشة.",
                         [{"key": "x", "label": "س (X)", "default": str(preset.get("x", "400"))},
                          {"key": "y", "label": "ص (Y)", "default": str(preset.get("y", "300"))}],
                         preview, run)

        elif which == "click":
            def preview(v):
                btn = "شمال" if v["button"] == "left" else "يمين"
                times = "مرتين" if v["double"] == "أيوه" else "مرة واحدة"
                x, y = pc.cursor_pos()
                return ("هيدوس كليك %s %s في مكان الماوس الحالي (%d, %d)"
                        % (btn, times, x, y), True, "الكليك بيروح على النافذة اللي تحت المؤشر.")

            def run(v):
                if not self._cap_check():
                    return
                pc.click(v["button"], v["double"] == "أيوه")
                self._log("كليك %s %s" % (v["button"], "مرتين" if v["double"] == "أيوه" else "مرة"))

            self._dialog("دوس كليك", "بيستخدم مكان الماوس الحالي.",
                         [{"key": "button", "label": "الزرار", "kind": "choice",
                           "choices": ["left", "right"],
                           "default": preset.get("button", "left")},
                          {"key": "double", "label": "دبل كليك", "kind": "choice",
                           "choices": ["لا", "أيوه"],
                           "default": preset.get("double", "لا")}],
                         preview, run)

        elif which == "type":
            def preview(v):
                t = v["text"]
                if not t.strip():
                    return "—", False, "اكتب النص الأول."
                return ("هيكتب %d حرف في النافذة اللي عليها التركيز دلوقتي:\n\n%s"
                        % (len(t), t[:400]), True,
                        "دوس على المكان اللي عايز تكتب فيه قبل التنفيذ.")

            def run(v):
                if not self._cap_check():
                    return
                n = pc.type_text(v["text"])
                self._log("كتب %d حرف" % n)

            self._dialog("اكتب نص", "بيتكتب في النافذة اللي عليها التركيز.",
                         [{"key": "text", "label": "النص", "kind": "multiline",
                           "height": 8, "default": preset.get("text", "")}],
                         preview, run)

        elif which == "keys":
            def preview(v):
                combo = v["combo"]
                try:
                    codes = pc.parse_combo(combo)
                except Exception as e:
                    return "—", False, str(e)
                return ("هيضغط: %s  (%d زرار)" % (combo, len(codes)), True,
                        "الاختصار بيروح على البرنامج اللي عليه التركيز.")

            def run(v):
                if not self._cap_check():
                    return
                pc.press_keys(v["combo"])
                self._log("ضغط %s" % v["combo"])

            self._dialog("اضغط زراير", "اكتب الاختصار بعلامة + بين الزراير.",
                         [{"key": "combo", "label": "الاختصار",
                           "default": preset.get("combo", "ctrl+s")}],
                         preview, run)

        elif which == "shot":
            def preview(v):
                w, h = pc.screen_size()
                return ("هياخد صورة للشاشة كلها (%dx%d) ويعرضها هنا في الشات." % (w, h),
                        True, "")

            def run(v):
                if not self._cap_check():
                    return
                path = str(config.data_dir() / ("shot-%s.png" % time.strftime("%H%M%S")))
                info = pc.grab_screen(path)
                self.show_image(path, "صورة الشاشة (%dx%d)" % (info["width"], info["height"]))
                self._log("صورة شاشة اتحفظت: %s" % path)

            self._dialog("صورة للشاشة", "بياخد الشاشة كلها زي ما هي.", [], preview, run)

        elif which == "open":
            def preview(v):
                p = v["path"]
                if not p:
                    return "—", False, "اختار ملف أو برنامج."
                if not Path(p).exists():
                    return "—", False, "المسار مش موجود."
                return ("هيفتح: %s\nبالبرنامج الافتراضي على ويندوز." % p, True, "")

            def run(v):
                pc.open_path(v["path"])
                self._log("فتح: %s" % v["path"])

            self._dialog("افتح ملف أو برنامج", "بيفتح بالبرنامج الافتراضي.",
                         [{"key": "path", "label": "المسار", "kind": "file",
                           "default": preset.get("path", "")}],
                         preview, run)

    # ------------------------------------------------------- بناء مشاريع جودوت
    def open_godot_new(self, preset: dict = None):
        preset = preset or {}
        labels = [v[0] for v in godot.TEMPLATES.values()]
        by_label = {v[0]: k for k, v in godot.TEMPLATES.items()}
        try:
            home_root = str(filesmod.default_roots()[0])
        except Exception:
            home_root = str(Path.home())

        def preview(v):
            name = v["name"].strip()
            if not name:
                return "—", False, "اكتب اسم المشروع."
            target = Path(v["dir"] or home_root) / name
            body = "هيتعمل مشروع في:\n%s\n\nالملفات:\n" % target
            body += "\n".join("  " + f for f in
                              ("project.godot", "scenes/main.tscn", "scripts/main.gd",
                               "README.txt"))
            return body, True, "القالب: %s" % v["template"]

        def run(v):
            try:
                info = godot.new_project(self.cfg, v["dir"], v["name"],
                                         by_label.get(v["template"], "2d"))
            except Exception as e:
                self.add_err(str(e))
                return
            self.add_sys("المشروع اتعمل: %s" % info["dir"])
            for f in info["tree"]:
                self._append("  %s\n" % f, ("out",))
            self._log("عمل مشروع جودوت «%s» (%d ملف)" % (info["name"], len(info["files"])))
            if v.get("open") == "أيوه":
                if not self.tools.get("godot"):
                    self.add_err("المشروع جاهز، بس مش لاقي جودوت. حدد مساره من القائمة.")
                    return
                try:
                    built = bridge.build("open_godot", {"project": info["dir"]}, self.tools)
                except Exception as e:
                    self.add_err(str(e))
                    return
                self._run_built("open_godot", built)

        self._dialog("مشروع جودوت جديد",
                     "بيكتب ملفات المشروع بالصيغة الرسمية (config_version=5) وبعدها يفتحه.",
                     [{"key": "dir", "label": "الفولدر", "kind": "dir",
                       "default": preset.get("dir") or home_root},
                      {"key": "name", "label": "اسم المشروع",
                       "default": preset.get("name", "")},
                      {"key": "template", "label": "القالب", "kind": "choice",
                       "choices": labels, "default": preset.get("template") or labels[0]},
                      {"key": "open", "label": "افتح في جودوت", "kind": "choice",
                       "choices": ["أيوه", "لا"], "default": "أيوه"}],
                     preview, run)

    def open_godot_add(self, preset: dict = None):
        preset = preset or {}

        def preview(v):
            if not v["project"]:
                return "—", False, "اختار فولدر المشروع."
            if not v["name"].strip():
                return "—", False, "اكتب اسم المشهد أو السكربت."
            sub = "scenes" if v["kind"] == "مشهد" else "scripts"
            ext = ".tscn" if v["kind"] == "مشهد" else ".gd"
            return ("هيتضاف: %s\nجوه المشروع: %s"
                    % (Path(v["project"]) / sub / (v["name"].strip() + ext), v["project"]),
                    True, "")

        def run(v):
            try:
                if v["kind"] == "مشهد":
                    info = godot.add_scene(self.cfg, v["project"], v["name"])
                else:
                    info = godot.add_script(self.cfg, v["project"], v["name"])
            except Exception as e:
                self.add_err(str(e))
                return
            self.add_sys("اتضاف: %s" % info["path"])
            for f in info["tree"]:
                self._append("  %s\n" % f, ("out",))
            self._log("ضاف %s في مشروع جودوت" % Path(info["path"]).name)

        self._dialog("أضف مشهد أو سكربت",
                     "بيضيف ملف جوه مشروع جودوت موجود.",
                     [{"key": "project", "label": "المشروع", "kind": "dir",
                       "default": preset.get("project", "")},
                      {"key": "kind", "label": "النوع", "kind": "choice",
                       "choices": ["مشهد", "سكربت"], "default": "مشهد"},
                      {"key": "name", "label": "الاسم", "default": preset.get("name", "")}],
                     preview, run)

    # ----------------------------------------------------------- ملفات الجهاز
    def open_file_action(self, which: str, preset: dict = None):
        preset = preset or {}
        roots_txt = " · ".join(str(r) for r in filesmod.roots(self.cfg))

        if which == "read":
            def preview(v):
                d = filesmod.read_text(v["path"], self.cfg, limit=4000)
                return (d["text"][:3000] + ("\n…" if d["truncated"] else ""), True,
                        "حجم الملف %d بايت." % d["size"])

            def run(v):
                d = filesmod.read_text(v["path"], self.cfg)
                self.add_sys("محتوى %s:" % Path(v["path"]).name)
                self._append(d["text"][:20000] + "\n", ("cmd",))
                self._log("قرا الملف %s (%d بايت)" % (d["path"], d["size"]))

            self._dialog("اقرا ملف", "من مجلداتك: %s" % roots_txt,
                         [{"key": "path", "label": "الملف", "kind": "file",
                           "default": preset.get("path", "")}], preview, run)

        elif which == "write":
            def preview(v):
                p = Path(v["path"])
                exists = p.exists()
                old = p.read_text(encoding="utf-8", errors="replace") if exists else ""
                diff = filesmod.preview_change(old, v["content"]) if exists else "(ملف جديد)"
                return diff[:2500], True, ("هيستبدل الملف وهيعمل نسخة .bak" if exists
                                           else "ملف جديد هيتعمل")

            def run(v):
                info = filesmod.write_text(v["path"], v["content"], self.cfg)
                self._log("كتب الملف %s (%d بايت)%s"
                          % (info["path"], info["bytes"],
                             " · نسخة احتياطية: %s" % Path(info["bak"]).name if info["bak"] else ""))

            self._dialog("اكتب ملف", "من مجلداتك: %s" % roots_txt,
                         [{"key": "path", "label": "الملف", "kind": "save"},
                          {"key": "content", "label": "المحتوى", "kind": "multiline",
                           "height": 10, "mono": True}], preview, run)

        elif which == "replace":
            def preview(v):
                p = Path(v["path"])
                if not p.is_file():
                    return "—", False, "اختار ملف موجود."
                text = p.read_text(encoding="utf-8", errors="replace")
                n = text.count(v["old"]) if v["old"] else 0
                if not v["old"]:
                    return "—", False, "اكتب النص القديم."
                if n == 0:
                    return "—", False, "النص ده مش موجود في الملف."
                i = text.find(v["old"])
                around = text[max(0, i - 80):i + len(v["old"]) + 80]
                return ("هيستبدل %d مرة.\n\nقبل:\n%s\n\nبعد:\n%s"
                        % (n, around, around.replace(v["old"], v["new"])),
                        True, "هيتعمل نسخة .bak قبل التعديل.")

            def run(v):
                info = filesmod.replace_text(v["path"], v["old"], v["new"], self.cfg)
                self._log("استبدل %d مرة في %s%s"
                          % (info["count"], Path(info["path"]).name,
                             " · نسخة: %s" % Path(info["bak"]).name if info["bak"] else ""))

            self._dialog("استبدل نص", "بيستبدل نص جوه ملف واحد.",
                         [{"key": "path", "label": "الملف", "kind": "file",
                           "default": preset.get("path", "")},
                          {"key": "old", "label": "النص القديم", "kind": "multiline",
                           "height": 3, "default": preset.get("old", "")},
                          {"key": "new", "label": "النص الجديد", "kind": "multiline",
                           "height": 3, "default": preset.get("new", "")}],
                         preview, run)

        elif which == "mkdir":
            def preview(v):
                p = Path(v["path"])
                return ("هيعمل فولدر: %s" % p, True,
                        "موجود بالفعل." if p.exists() else "")

            def run(v):
                info = filesmod.make_dir(v["path"], self.cfg)
                self._log("عمل فولدر %s" % info["path"])

            self._dialog("اعمل فولدر", "من مجلداتك: %s" % roots_txt,
                         [{"key": "path", "label": "المسار", "kind": "dir"}], preview, run)

        elif which == "list":
            def preview(v):
                d = filesmod.list_dir(v["path"], self.cfg)
                lines = ["%s  %s" % ("📁" if it["dir"] else "  ", it["name"]) for it in d["items"]]
                return "\n".join(lines[:40]) or "(فاضي)", True, "%d عنصر." % d["count"]

            def run(v):
                d = filesmod.list_dir(v["path"], self.cfg)
                self.add_sys("محتوى %s:" % d["path"])
                for it in d["items"][:60]:
                    self._append(("%s%s\n" % ("[فولدر] " if it["dir"] else "", it["name"])), ("out",))
                self._log("عرض فولدر %s (%d عنصر)" % (d["path"], d["count"]))

            self._dialog("اعرض فولدر", "من مجلداتك: %s" % roots_txt,
                         [{"key": "path", "label": "الفولدر", "kind": "dir",
                           "default": preset.get("path", "")}], preview, run)

    # ------------------------------------------------------------------ الصور
    def show_image(self, path, caption=""):
        try:
            img = tk.PhotoImage(file=path)
        except Exception as e:
            self.add_err("مقدرتش أعرض الصورة: %s" % e)
            return
        # تصغير لو الصورة كبيرة
        factor = max(1, int(img.width() / 640) + 1)
        if factor > 1:
            img = img.subsample(factor, factor)
        self._img_refs.append(img)
        if caption:
            self.add_sys(caption)
        self.chat.configure(state="normal")
        self.chat.image_create("end", image=img, padx=4, pady=4)
        self.chat.insert("end", "\n")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    # ------------------------------------------------------------- الإرفاق
    def attach_files(self):
        paths = filedialog.askopenfilenames(title="اختار ملفات ترفقها لغيث")
        for p in paths or ():
            try:
                info = filesmod.describe(p)
            except Exception as e:
                self.add_err(str(e))
                continue
            if any(a["path"] == info["path"] for a in self.attachments):
                continue
            self.attachments.append(info)
        self._refresh_attach_bar()

    def _refresh_attach_bar(self):
        if not self.attachments:
            self.attach_bar.pack_forget()
            return
        names = " · ".join("%s (%dك)" % (a["name"], max(1, a["size"] // 1024))
                           for a in self.attachments)
        self.lbl_attach.configure(text="مرفق: " + names + "   ✕ مسح")
        self.attach_bar.pack(side="top", fill="x", before=self.composer)

    def clear_attachments(self, _event=None):
        self.attachments = []
        self._refresh_attach_bar()

    def _attachment_payload(self) -> str:
        chunks = []
        budget = 7500
        for a in self.attachments:
            if a["kind"] == "text":
                try:
                    with open(a["path"], "r", encoding="utf-8", errors="replace") as fh:
                        body = fh.read(6000)
                    body = body[:max(500, budget)]
                    budget -= len(body)
                    chunks.append("--- ملف مرفق: %s ---\n%s%s"
                                  % (a["name"], body,
                                     "\n…(الباقي مقطوع، السيرفر بياخد 8000 حرف)"
                                     if len(body) >= 6000 else ""))
                except Exception as e:
                    chunks.append("--- ملف مرفق: %s (مقدرتش أقراه: %s) ---" % (a["name"], e))
            elif a["kind"] == "image":
                chunks.append("[صورة مرفقة: %s — %d كيلوبايت]" % (a["name"], max(1, a["size"] // 1024)))
            else:
                chunks.append("[ملف مرفق: %s — %d كيلوبايت — %s]"
                              % (a["name"], max(1, a["size"] // 1024), a["ext"] or "ملف"))
        return "\n\n".join(chunks)

    def _hotkey_loop(self):
        codes = [0x11, 0x12, 0x51]  # Ctrl + Alt + Q
        while not self._closing:
            try:
                if pc.hotkey_down(codes):
                    self.q.put(("hotkey",))
                    time.sleep(0.8)
            except Exception:
                pass
            time.sleep(0.12)

    # ------------------------------------------------------------------- actions
    def open_action(self, action: str, params=None, from_chat=False):
        params = dict(params or {})
        if action == "godot_new":
            return self.open_godot_new(params)
        if action == "godot_add":
            return self.open_godot_add(params)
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

        roots_lbl = tk.Label(dlg, text="", bg=BG, fg=DIM, font=FONT_META, anchor="e",
                             justify="right", wraplength=600)
        roots_lbl.pack(fill="x", padx=28, pady=(6, 0))

        def refresh_roots():
            extra = self.cfg.get("extra_roots") or []
            roots_lbl.configure(text="مجلدات مسموحة إضافية: " +
                                (" · ".join(extra) if extra else "مفيش"))

        def add_root():
            p = filedialog.askdirectory(parent=dlg, title="اختار فولدر يشتغل فيه غيث")
            if not p:
                return
            extra = list(self.cfg.get("extra_roots") or [])
            if p not in extra:
                extra.append(p)
            self.cfg["extra_roots"] = extra
            config.save(self.cfg)
            refresh_roots()

        def clear_roots():
            self.cfg["extra_roots"] = []
            config.save(self.cfg)
            refresh_roots()

        refresh_roots()
        rootbtns = tk.Frame(dlg, bg=BG)
        rootbtns.pack(fill="x", padx=28, pady=(4, 0))
        ar = tk.Label(rootbtns, text="أضف فولدر", bg=BG, fg=MUTED, font=FONT_META)
        ar.pack(side="right")
        hover(ar, BG, SURFACE)
        ar.bind("<Button-1>", lambda e: add_root())
        cr = tk.Label(rootbtns, text="مسح", bg=BG, fg=DIM, font=FONT_META)
        cr.pack(side="right", padx=10)
        hover(cr, BG, SURFACE)
        cr.bind("<Button-1>", lambda e: clear_roots())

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
        dlg.geometry("700x580" if first_run else "700x540")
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
                    "المفتاح لازم يبدأ بـghi. اللي لصقته %d حرف ومش شكله مفتاح غيث."
                    % len(key), parent=dlg)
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
