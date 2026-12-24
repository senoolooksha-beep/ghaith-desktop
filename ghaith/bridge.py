"""لوحة الأدوات: بلندر وجودوت بس، من سطر الأوامر.

القاعدة الأساسية: مفيش أي طريقة لتنفيذ أمر حر من الواجهة. كل أمر بيتبني هنا
من قائمة أفعال ثابتة (خمسة بس)، والمتحكم في المسارات لازم يكون ملف/مجلد موجود
وجوه واحد من مجلدات المستخدم المسموحة.
"""
from __future__ import annotations

import os
import shutil
import string
from pathlib import Path

IS_WINDOWS = os.name == "nt"

# الأفعال المسموحة. أي حاجة برّا القائمة دي مش بتنفذ.
ACTIONS = {
    "open_blend": "افتح ملف بلندر",
    "run_script": "شغّل سكربت بايثون في بلندر (من غير واجهة)",
    "render": "رندر مقطع فريمات",
    "open_godot": "افتح مشروع جودوت",
    "godot_export": "اعمل إكسبورت لمشروع جودوت",
    "godot_new": "مشروع جودوت جديد",
    "godot_add": "أضف مشهد أو سكربت لمشروع جودوت",
}

WRITE_ACTIONS = {"render", "godot_export"}


class BridgeError(Exception):
    pass


def _desktop() -> Path:
    for cand in (
        Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop",
        Path(os.environ.get("USERPROFILE", str(Path.home()))) / "OneDrive" / "Desktop",
        Path.home() / "Desktop",
    ):
        if cand.is_dir():
            return cand
    return Path.home()


def allowed_roots() -> list:
    roots = [Path.home(), _desktop()]
    for env in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"):
        v = os.environ.get(env)
        if v and Path(v).is_dir():
            roots.append(Path(v))
    for name in ("Documents", "Downloads", "Videos", "Pictures"):
        p = Path.home() / name
        if p.is_dir():
            roots.append(p)
    seen, out = set(), []
    for r in roots:
        try:
            key = str(r.resolve()).lower()
        except Exception:
            continue
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def is_allowed_path(p) -> bool:
    try:
        target = Path(p).resolve()
    except Exception:
        return False
    for root in allowed_roots():
        try:
            root_r = root.resolve()
        except Exception:
            continue
        try:
            target.relative_to(root_r)
            return True
        except ValueError:
            continue
    return False


def _candidates_blender() -> list:
    """أماكن بلندر المتوقعة، وأولها مجلد على الديسكتوب."""
    out = []
    desktop = _desktop()
    for pattern in ("blender*", "Blender*", "Blender Foundation*", "برامج*"):
        for base in desktop.glob(pattern):
            if base.is_dir():
                out.extend(base.glob("**/blender.exe"))
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        root = os.environ.get(env)
        if not root:
            continue
        for pattern in ("Blender Foundation/Blender*/blender.exe",
                        "Programs/Blender Foundation/Blender*/blender.exe"):
            out.extend(Path(root).glob(pattern))
    which = shutil.which("blender")
    if which:
        out.append(Path(which))
    return [p for p in out if p and p.is_file()]


def _candidates_godot() -> list:
    out = []
    desktop = _desktop()
    for base in [desktop, Path.home() / "Downloads", Path.home() / "Documents"]:
        if not base.is_dir():
            continue
        for pattern in ("Godot*.exe", "godot*.exe", "**/Godot_v*.exe"):
            try:
                out.extend(base.glob(pattern))
            except Exception:
                pass
    for env in ("PROGRAMFILES", "LOCALAPPDATA"):
        root = os.environ.get(env)
        if not root:
            continue
        for pattern in ("Godot*/Godot*.exe", "Programs/Godot*/Godot*.exe"):
            out.extend(Path(root).glob(pattern))
    for name in ("godot", "godot.exe", "Godot.exe"):
        which = shutil.which(name)
        if which:
            out.append(Path(which))
    seen, uniq = set(), []
    for p in out:
        if not p or not p.is_file():
            continue
        key = str(p).lower()
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    return uniq


def detect() -> dict:
    """يرجّع المسارات المكتشفة لبلندر وجودوت."""
    blender = _candidates_blender()
    godot = _candidates_godot()
    return {
        "blender": str(blender[0]) if blender else "",
        "blender_all": [str(p) for p in blender],
        "godot": str(godot[0]) if godot else "",
        "godot_all": [str(p) for p in godot],
    }


def _need_file(p, label):
    if not p:
        raise BridgeError("اختار %s الأول." % label)
    path = Path(p)
    if not path.is_file():
        raise BridgeError("%s مش موجود: %s" % (label, p))
    if not is_allowed_path(path):
        raise BridgeError("المسار ده برّا المجلدات المسموحة: %s" % p)
    return path


def _need_dir(p, label):
    if not p:
        raise BridgeError("اختار %s الأول." % label)
    path = Path(p)
    if not path.is_dir():
        raise BridgeError("%s مش موجود: %s" % (label, p))
    if not is_allowed_path(path):
        raise BridgeError("المسار ده برّا المجلدات المسموحة: %s" % p)
    return path


def build(action: str, params: dict, tools: dict) -> dict:
    """يبني الأمر بالظبط زي ما هيتنفذ، من غير ما ينفذ حاجة.

    يرجّع {"argv": [...], "cwd": ..., "label": ..., "writes": bool, "preview": "..."}
    """
    if action not in ACTIONS:
        raise BridgeError("فعل غير مسموح: %s" % action)
    params = params or {}
    tools = tools or {}

    if action in ("open_blend", "run_script", "render"):
        exe = tools.get("blender") or ""
        if not exe or not Path(exe).is_file():
            raise BridgeError("مش لاقي بلندر على الجهاز. حدد مساره من لوحة الأدوات.")
    else:
        exe = tools.get("godot") or ""
        if not exe or not Path(exe).is_file():
            raise BridgeError("مش لاقي جودوت على الجهاز. حدد مساره من لوحة الأدوات.")

    if action == "open_blend":
        blend = _need_file(params.get("blend"), "ملف .blend")
        return _job([exe, str(blend)], blend.parent, "فتح %s في بلندر" % blend.name, False)

    if action == "run_script":
        script = _need_file(params.get("script"), "ملف السكربت")
        blend = params.get("blend")
        argv = [exe, "-b"]
        if blend:
            argv.append(str(_need_file(blend, "ملف .blend")))
        argv += ["-P", str(script)]
        return _job(argv, script.parent, "تشغيل %s في بلندر" % script.name, False)

    if action == "render":
        blend = _need_file(params.get("blend"), "ملف .blend")
        out_dir = params.get("out_dir") or str(blend.parent / "render")
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        if not is_allowed_path(out_dir):
            raise BridgeError("مجلد النتيجة برّا المجلدات المسموحة.")
        start = _int(params.get("start"), 1, "أول فريم")
        end = _int(params.get("end"), 1, "آخر فريم")
        if end < start:
            raise BridgeError("آخر فريم لازم يكون أكبر من أو يساوي أول فريم.")
        argv = [exe, "-b", str(blend), "-o",
                str(Path(out_dir) / "frame_####"), "-s", str(start), "-e", str(end), "-a"]
        return _job(argv, blend.parent,
                    "رندر فريمات %d إلى %d من %s" % (start, end, blend.name), True)

    if action == "open_godot":
        proj = _godot_project(params.get("project"))
        return _job([exe, "--path", str(proj), "-e"], proj, "فتح مشروع جودوت", False)

    if action == "godot_export":
        proj = _godot_project(params.get("project"))
        preset = (params.get("preset") or "").strip()
        if not preset:
            raise BridgeError("اكتب اسم الـpreset اللي في export_presets.cfg.")
        out = params.get("out") or str(proj / (proj.name + ".exe"))
        if not is_allowed_path(out):
            raise BridgeError("مسار الإكسبورت برّا المجلدات المسموحة.")
        argv = [exe, "--headless", "--path", str(proj), "--export-release", preset, str(out)]
        return _job(argv, proj, "إكسبورت %s" % preset, True)

    raise BridgeError("فعل غير معروف.")


def _job(argv, cwd, label, writes) -> dict:
    return {
        "argv": [str(a) for a in argv],
        "cwd": str(cwd),
        "label": label,
        "writes": bool(writes),
        "preview": preview(argv, cwd),
    }


def preview(argv, cwd=None) -> str:
    """نص الأمر زي ما هيتكتب في الـCMD، مع علامات تنصيص عند اللزوم."""
    parts = []
    for a in argv:
        a = str(a)
        parts.append('"%s"' % a if (" " in a or "\t" in a) else a)
    line = " ".join(parts)
    if cwd:
        line = "cd /d \"%s\" && %s" % (cwd, line)
    return line


def _int(value, default, label):
    if value in (None, ""):
        return default
    try:
        n = int(str(value).strip())
    except Exception:
        raise BridgeError("%s لازم يكون رقم." % label)
    if n < 0 or n > 1000000:
        raise BridgeError("%s برقم غريب." % label)
    return n


def _godot_project(p) -> Path:
    if not p:
        raise BridgeError("اختار مجلد مشروع جودوت.")
    path = Path(p)
    if path.is_file() and path.name == "project.godot":
        path = path.parent
    path = _need_dir(path, "مجلد مشروع جودوت")
    if not (path / "project.godot").is_file():
        raise BridgeError("المجلد ده مش مشروع جودوت (مفيش project.godot).")
    return path


def describe_tools(tools: dict) -> str:
    b = tools.get("blender") or "مش ملاقيه"
    g = tools.get("godot") or "مش ملاقيه"
    return "بلندر: %s\nجودوت: %s" % (b, g)
