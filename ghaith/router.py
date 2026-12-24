"""فهم أوامر الأدوات من الشات.

مش بنخلي أي حد برّه الجهاز يبعت أمر. اللي بيحصل: رسالة ياسين في الشات
بتتقري محليًا هنا، ولو فيها طلب أداة واضح بنجهّز نفس الأمر المحدود اللي في
اللوحة، ونعرضه عليه يأكده. لو الرسالة عادية بتروح لغيث عادي.

القواعد هنا بتفهم العربي المصري، وبتدوّر على الملفات والمشاريع بالاسم جوه
المجلدات المسموحة. لو مش لاقي حاجة بتقول كده بصراحة بدل ما تخمّن.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import files as filesmod

# ---------------------------------------------------------------- تطبيع النص
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0670\u0640]")
_SWAP = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه",
         "ؤ": "و", "ئ": "ي", "ﻻ": "لا"}


def norm(text: str) -> str:
    t = _TASHKEEL.sub("", text or "")
    for a, b in _SWAP.items():
        t = t.replace(a, b)
    t = t.replace("\u200f", "").replace("\u200e", "")
    t = re.sub(r"\s+", " ", t)
    return t.strip().lower()


def _has(text: str, *words) -> bool:
    return any(w in text for w in words)


def _latin(text: str, word: str) -> bool:
    return re.search(r"\b%s\b" % word, text, re.IGNORECASE) is not None


# ------------------------------------------------------------------ المسارات
_PATH = re.compile(r"([A-Za-z]:\\[^\n\r\"'<>|]+?)(?=$|[\s،,؛;:)\]]|\n)")
_QUOTED = re.compile(r"[\"“»]([^\"“”«»\n]{1,120})[\"”«]")
_EXT = r"(?:blend|py|txt|md|json|csv|png|jpe?g|exe|pdf|docx|xlsx|mp4|ini|log|zip)"
_FILE = re.compile(r"([^\s\"'،؛:,]+\." + _EXT + r")\b", re.IGNORECASE)


def _clean_path(p: str) -> str:
    return p.strip().strip('"“”«»').rstrip(".,،؛;:")


def _path_in(text: str) -> str:
    m = _PATH.search(text or "")
    return _clean_path(m.group(1)) if m else ""


def _quoted(text: str) -> str:
    m = _QUOTED.search(text or "")
    return m.group(1).strip() if m else ""


def _file_token(text: str) -> str:
    m = _FILE.search(text or "")
    return _clean_path(m.group(1)) if m else ""


def _after(text_norm: str, *keys) -> str:
    """الكلمة (أو كلمتين) اللي بعد مفتاح زي «مشروع» أو «اسمه»."""
    for k in keys:
        m = re.search(re.escape(k) + r"\s+(?:بتاع\s+|اللي\s+|باسم\s+|اسمه\s+)?"
                      r"([^\s،,.!؟]+(?:\s+[^\s،,.!؟]+)?)", text_norm)
        if m:
            return m.group(1).strip()
    return ""


_STOP = {"في", "على", "بتاع", "اللي", "علي", "جوه", "داخل", "عندي", "الي", "و", "او"}


def _candidates(t: str) -> list:
    """كل الكلمات المرشحة تكون اسم مشروع، من غير كلمات وصل."""
    words = t.split()
    out = []
    for i, w in enumerate(words):
        if w in ("مشروع", "اسمه", "باسم", "بتاع", "فولدر", "ملف", "على", "في"):
            pass
        if w in ("مشروع", "اسمه", "باسم", "بتاع", "فولدر", "ملف", "على", "في"):
            for j in range(i + 1, min(i + 3, len(words))):
                cand = words[j]
                if cand in _STOP or cand in ("مشروع", "جودوت", "بلندر", "بتاع",
                                             "اسمه", "باسم", "اسم", "جديد", "مشهد",
                                             "سكريبت"):
                    continue
                if cand not in out:
                    out.append(cand)
                break
    return out


def _bare(token: str) -> str:
    """يشيل «ال» من أول الكلمة عشان المقارنة بالاسم."""
    tok = norm(token)
    if tok.startswith("ال") and len(tok) > 3:
        tok = tok[2:]
    return tok


def _scan(cfg, want_files=(), want_project=False, token="", limit=1):
    """يدوّر جوه المجلدات المسموحة بالاسم. بيرجع ليستة مسارات."""
    try:
        roots = filesmod.roots(cfg or {})
    except Exception:
        roots = []
    tok = _bare(token) if token else ""
    hits = []
    skip = {"node_modules", ".git", "__pycache__", "appdata", "windows",
            "program files", "program files (x86)", "$recycle.bin"}
    for root in roots:
        try:
            base = Path(root)
            if not base.is_dir():
                continue
        except Exception:
            continue
        depth0 = len(base.parts)
        for dirpath, dirnames, filenames in os.walk(base):
            here = Path(dirpath)
            if len(here.parts) - depth0 > 4:
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d.lower() not in skip]
            low = [f.lower() for f in filenames]
            if want_project and "project.godot" in low:
                name = norm(here.name)
                if not tok or tok in name or name.endswith(tok) or tok in _bare(here.name):
                    hits.append(str(here))
            if want_files:
                for f in filenames:
                    if not f.lower().endswith(tuple(want_files)):
                        continue
                    stem = _bare(Path(f).stem)
                    if not tok or tok in stem or stem == tok or tok in norm(f):
                        hits.append(str(here / f))
            if len(hits) >= limit * 4:
                break
        if len(hits) >= limit * 4:
            break
    hits.sort(key=lambda p: (len(Path(p).parts), len(p)))
    return hits[:limit]


def _resolve_file(token: str, cfg, exts) -> str:
    token = (token or "").strip()
    if not token:
        return ""
    if re.match(r"^[A-Za-z]:\\", token) or token.startswith("\\\\"):
        return token
    if Path(token).is_absolute():
        return token
    hits = _scan(cfg, want_files=exts, token=token, limit=1)
    return hits[0] if hits else ""


def _resolve_project(token: str, cfg) -> str:
    token = (token or "").strip()
    if token and (re.match(r"^[A-Za-z]:\\", token) or Path(token).is_absolute()):
        return token
    if token:
        hits = _scan(cfg, want_project=True, token=token, limit=1)
        return hits[0] if hits else ""
    # مفيش اسم: لو فيه مشروع واحد بس في مجلداته، هو ده
    hits = _scan(cfg, want_project=True, token="", limit=2)
    return hits[0] if len(hits) == 1 else ""


def _resolve_project_any(tokens, cfg) -> str:
    for tok in tokens or []:
        hit = _resolve_project(tok, cfg)
        if hit:
            return hit
    return _resolve_project("", cfg)


# ---------------------------------------------------------------- أنواع الطلب
_PC = {"move": "حرّك الماوس", "click": "دوس كليك", "type": "اكتب نص",
       "keys": "اضغط زراير", "shot": "صورة للشاشة", "open": "افتح ملف أو برنامج"}
_FILES = {"read": "اقرا ملف", "write": "اكتب ملف", "replace": "استبدل نص",
          "mkdir": "اعمل فولدر", "list": "اعرض فولدر"}


def _pc(which, params, note=""):
    return {"kind": "pc", "which": which, "label": _PC[which],
            "params": params, "note": note}


def _files(which, params, note=""):
    return {"kind": "files", "which": which, "label": _FILES[which],
            "params": params, "note": note}


def _tool(action, params, note=""):
    from . import bridge
    return {"kind": "tool", "action": action, "label": bridge.ACTIONS.get(action, action),
            "params": params, "note": note}


_QUESTION = re.compile(r"^(ازاي|إزاي|هل|ليه|ليي|ايه|إيه|امتى|فين|كام|مين|يعني|اشرح|قولي|عايز اتعلم|عايز افهم)")
_COMBO = re.compile(r"\b((?:ctrl|control|alt|shift|win|windows|cmd|f\d{1,2})"
                    r"(?:\s*\+\s*(?:ctrl|control|alt|shift|win|windows|cmd|f\d{1,2}|[a-z0-9]))+)\b",
                    re.IGNORECASE)


def detect(text: str, tools: dict = None, cfg: dict = None):
    """يرجّع dict فيه kind/label/params/note، أو None لو الرسالة مش طلب أداة."""
    raw = text or ""
    t = norm(raw)
    if not t:
        return None

    # رسالة طويلة أو متعددة السطور أو فيها ماركداون/قوايم/كود: دي كلام، مش أمر.
    if len(raw) > 160 or "\n" in raw.strip() or "\r" in raw:
        return None
    if any(mark in raw for mark in ("```", "###", "##", "**", "\t", "•", "- ", "* ")):
        return None
    # أي سؤال في الرسالة: نخليه للشات
    if "؟" in raw or "?" in raw:
        return None

    # الفعل لازم يكون في أول كام كلمة، مش مجرد موجود في نص الكلام
    head = " ".join(t.split()[:4])

    path = _path_in(raw)
    quoted = _quoted(raw)
    fname = _file_token(raw)

    # سؤال واضح ومفيش مسار كامل: نخليه للشات
    if not path and (_QUESTION.match(t) or t.rstrip().endswith(("؟", "?"))):
        return None

    # ---------------------------------------------------------- الكمبيوتر
    if _has(head, "سكرين شوت", "screenshot", "صوره للشاشه", "صور الشاشه", "صورة الشاشه",
            "صورلي الشاشه", "خد صوره", "التقط الشاشه", "صور"):
        return _pc("shot", {})

    if _has(head, "حرك", "انقل", "ودي", "move") and _has(t, "الماوس", "mouse", "المؤشر"):
        nums = re.findall(r"-?\d+", t)
        if len(nums) >= 2:
            return _pc("move", {"x": nums[0], "y": nums[1]})
        return _pc("move", {}, "مفيش إحداثيات في الرسالة، اكتب س وص بنفسك.")

    if _has(head, "كليك", "click", "دوس", "دوسه"):
        button = "right" if _has(t, "يمين", "right") else "left"
        double = "أيوه" if _has(t, "دبل", "double", "مرتين") else "لا"
        return _pc("click", {"button": button, "double": double})

    if _has(head, "اضغط", "press") and _COMBO.search(t):
        m = _COMBO.search(t)
        return _pc("keys", {"combo": m.group(1).replace(" ", "")})

    if _has(head, "اكتب") and not _has(t, "اكتب ملف", "اكتب فايل"):
        body = ""
        if ":" in raw:
            body = raw.split(":", 1)[1].strip()
        elif quoted:
            body = quoted
        if body:
            return _pc("type", {"text": body})
        if _has(t, "اكتب نص", "اكتبلي", "اكتب في"):
            return _pc("type", {}, "اكتب النص اللي عايزه في الخانة.")

    # ---------------------------------------------------------- الملفات
    target = path or (quoted if quoted else fname)

    if _has(head, "استبدل", "replace") and not _has(t, "بدل الماوس"):
        hit = _resolve_file(target, cfg, (".txt", ".md", ".py", ".json", ".csv", ".ini"))
        return _files("replace", {"path": hit},
                      "" if hit else "حدد الملف اللي عايز تعدله.")

    if _has(head, "اعمل فولدر", "انشئ فولدر", "فولدر", "mkdir") and \
            _has(t, "فولدر", "folder", "mkdir"):
        name = path or quoted or (_candidates(t) or [""])[0]
        if name and not (re.match(r"^[A-Za-z]:\\", name) or Path(name).is_absolute()):
            try:
                name = str(filesmod.default_roots()[0] / name)
            except Exception:
                pass
        return _files("mkdir", {"path": name}, "" if name else "اكتب اسم الفولدر.")

    if _has(head, "اقرا", "read", "وريني", "افتحلي"):
        hit = _resolve_file(target, cfg,
                            (".txt", ".md", ".py", ".json", ".csv", ".log", ".ini"))
        if hit:
            return _files("read", {"path": hit})
        return _files("read", {}, "مش لاقي الملف ده في مجلداتك، حدده بنفسك.")

    if _has(head, "اعرض", "list", "ايه") and _has(t, "فولدر", "folder"):
        hit = path or quoted or _resolve_project_any(_candidates(t), cfg)
        return _files("list", {"path": hit})

    if _has(head, "اكتب ملف", "اكتب فايل", "احفظ"):
        hit = path or quoted or fname
        return _files("write", {"path": hit},
                      "" if hit else "اكتب مسار الملف اللي عايز تعمله.")

    # ---------------------------------------------------------- جودوت
    wants_godot = _has(t, "جودوت", "جودو") or _latin(t, "godot")
    wants_blender = _has(t, "بلندر") or _latin(t, "blender")
    wants_project = _has(t, "مشروع", "بروجكت") or _latin(t, "project")
    wants_open = _has(head, "افتح", "شغل", "ابدأ", "open", "run")
    wants_export = _has(head, "اكسبورت", "export", "اصدر", "بني", "ابني")

    wants_new = _has(head, "اعمل", "انشئ", "اعملي", "new", "جديد")
    wants_add = _has(head, "ضيف", "اضف", "أضف", "زود", "add")

    if wants_add and _has(t, "مشهد", "سكريبت", "script", "scene"):
        kind = "مشهد" if _has(t, "مشهد", "scene") else "سكريبت"
        cands = _candidates(t)
        proj = _resolve_project_any([quoted, path] + cands, cfg)
        name = ""
        for w in t.split():
            if w in ("مشهد", "scene", "سكريبت", "script"):
                continue
        m = re.search(r"(?:مشهد|سكريبت|scene|script)\s+(?:اسمه\s+)?([^\s،,.!؟]+)", t)
        if m and m.group(1) not in ("جودوت", "جديد"):
            name = m.group(1)
        return _tool("godot_add", {"project": proj, "kind": kind, "name": name},
                     "" if proj else "مش لاقي المشروع في مجلداتك، اختار الفولدر.")

    if wants_new and wants_project and wants_godot:
        name = ""
        m = re.search(r"(?:اسمه|باسم|اسم)\s+([^\s،,.!؟]+(?:\s+[^\s،,.!؟]+)?)", t)
        if m:
            name = m.group(1).strip()
        return _tool("godot_new", {"name": name},
                     "" if name else "اكتب اسم المشروع في الخانة.")

    if wants_export and (wants_godot or (wants_project and not wants_blender)):
        preset = ""
        m = re.search(r"preset[:\s]+([\w\-\.]+)", t, re.IGNORECASE)
        if m:
            preset = m.group(1)
        proj = _resolve_project_any([quoted, path] + _candidates(t), cfg)
        return _tool("godot_export", {"project": proj, "preset": preset},
                     "" if proj else "مش لاقي المشروع في مجلداتك، اختار الفولدر.")

    if wants_godot and wants_open:
        proj = _resolve_project_any([quoted, path] + _candidates(t), cfg)
        return _tool("open_godot", {"project": proj},
                     "" if proj else "مش لاقي مشروع جودوت في مجلداتك، اختار الفولدر.")

    # ---------------------------------------------------------- بلندر
    if wants_blender or fname.lower().endswith(".blend") or \
            (wants_project and wants_open and not wants_godot):
        if fname.lower().endswith(".py") or (quoted or path).lower().endswith(".py"):
            script = _resolve_file(quoted or path or fname, cfg, (".py",))
            return _tool("run_script", {"script": script},
                         "" if script else "مش لاقي السكربت، حدده بنفسك.")
        if _has(t, "رندر") or _latin(t, "render"):
            nums = re.findall(r"\d+", t)
            start = int(nums[0]) if len(nums) >= 1 else 1
            end = int(nums[1]) if len(nums) >= 2 else start
            blend = _resolve_file(quoted or path or fname, cfg, (".blend",))
            return _tool("render", {"blend": blend, "start": start, "end": end},
                         "" if blend else "مش لاقي ملف .blend بالاسم ده، حدده بنفسك.")
        if wants_open:
            blend = _resolve_file(quoted or path or fname, cfg, (".blend",))
            return _tool("open_blend", {"blend": blend},
                         "" if blend else "مش لاقي ملف .blend بالاسم ده، حدده بنفسك.")

    # ---------------------------------------------------------- افتح أي حاجة
    if wants_open and target:
        hit = _resolve_file(target, cfg, (".blend", ".exe", ".txt", ".pdf", ".png",
                                          ".jpg", ".jpeg", ".mp4", ".docx", ".py"))
        low = (hit or "").lower()
        if low.endswith(".blend"):
            return _tool("open_blend", {"blend": hit})
        if hit:
            try:
                if (Path(hit) / "project.godot").is_file():
                    return _tool("open_godot", {"project": hit})
            except Exception:
                pass
            return _pc("open", {"path": hit})
        if path:
            return _pc("open", {"path": path})
        return _pc("open", {}, "مش لاقي المسار ده في مجلداتك، حدده بنفسك.")

    return None
