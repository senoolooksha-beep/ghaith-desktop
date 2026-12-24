"""أدوات غيث اللي بيشوفها الموديل، وتنفيذها على جهاز المستخدم.

كل أداة هنا بتتنفذ على جهاز ياسين بعد ما يشوف شاشة تأكيد فيها البنود
بالظبط. الأسماء هنا هي نفسها اللي بترجع في tool_calls.
"""
from __future__ import annotations

from pathlib import Path

from . import bridge, files as filesmod, godot, pc

_DESKTOP = "on the user's Windows machine"


def _t(name, desc, props=None, required=None):
    return {"name": name,
            "description": "%s (%s)" % (desc, _DESKTOP),
            "parameters": {"type": "object", "properties": props or {},
                           "required": required or []}}


S = {"type": "string"}

TOOLS = [
    _t("screenshot", "Take a screenshot of the user's screen and show it in the chat",
       {}, []),
    _t("mouse_move", "Move the mouse pointer to screen coordinates on the user's machine",
       {"x": {"type": "integer", "description": "screen X"},
        "y": {"type": "integer", "description": "screen Y"}}, ["x", "y"]),
    _t("mouse_click", "Click the mouse on the user's machine at the current pointer position",
       {"button": {"type": "string", "enum": ["left", "right"]},
        "double": {"type": "boolean", "description": "double click"}}, []),
    _t("type_text", "Type text with the keyboard into the focused window on the user's machine",
       {"text": {"type": "string"}}, ["text"]),
    _t("press_keys", "Press a keyboard shortcut such as ctrl+s or alt+tab on the user's machine",
       {"combo": {"type": "string", "description": "like ctrl+s"}}, ["combo"]),
    _t("open_path", "Open a file or program on the user's machine with its default app",
       {"path": S}, ["path"]),
    _t("read_file", "Read a text file from the user's Desktop, Documents or Downloads",
       {"path": S}, ["path"]),
    _t("write_file", "Write or overwrite a text file on the user's machine, keeping a .bak",
       {"path": S, "content": {"type": "string"}}, ["path", "content"]),
    _t("replace_text", "Replace exact text inside a file on the user's machine, keeping a .bak",
       {"path": S, "old": S, "new": S}, ["path", "old", "new"]),
    _t("make_dir", "Create a folder on the user's machine",
       {"path": S}, ["path"]),
    _t("list_dir", "List the contents of a folder on the user's machine",
       {"path": S}, ["path"]),
    _t("godot_new", "Create a whole new Godot 4 project on the user's machine (project.godot, "
                    "a main scene and a GDScript) and open it in Godot",
       {"name": {"type": "string", "description": "project name"},
        "template": {"type": "string", "enum": ["2d", "player", "3d"]},
        "dir": {"type": "string", "description": "parent folder, optional"}}, ["name"]),
    _t("godot_add", "Add a new scene or script file to an existing Godot project on the user's machine",
       {"project": {"type": "string", "description": "project folder path"},
        "kind": {"type": "string", "enum": ["scene", "script"]},
        "name": S}, ["project", "name"]),
    _t("open_godot", "Open an existing Godot project in the Godot editor on the user's machine",
       {"project": S}, ["project"]),
    _t("render_frames", "Render a frame range of a .blend file with Blender on the user's machine",
       {"blend": S,
        "start": {"type": "integer"}, "end": {"type": "integer"}}, ["blend"]),
    _t("open_blend", "Open a .blend file in Blender on the user's machine",
       {"blend": S}, ["blend"]),
    _t("run_blender_script", "Run a Python script inside Blender headless on the user's machine",
       {"script": S, "blend": S}, ["script"]),
]

BY_NAME = {t["name"]: t for t in TOOLS}

LABELS = {
    "screenshot": "صورة للشاشة",
    "mouse_move": "حرّك الماوس",
    "mouse_click": "دوس كليك",
    "type_text": "اكتب نص",
    "press_keys": "اضغط زراير",
    "open_path": "افتح ملف أو برنامج",
    "read_file": "اقرا ملف",
    "write_file": "اكتب ملف",
    "replace_text": "استبدل نص",
    "make_dir": "اعمل فولدر",
    "list_dir": "اعرض فولدر",
    "godot_new": "مشروع جودوت جديد",
    "godot_add": "أضف مشهد أو سكربت",
    "open_godot": "افتح مشروع جودوت",
    "render_frames": "رندر فريمات",
    "open_blend": "افتح ملف بلند",
    "run_blender_script": "شغّل سكربت بلندر",
}


def summary(name: str, args: dict) -> str:
    """سطر واحد يوصف الطلب قبل التنفيذ."""
    a = args or {}
    bits = []
    for k in ("path", "project", "blend", "script", "name", "text", "combo", "dir"):
        if a.get(k):
            v = str(a[k])
            bits.append(v if len(v) <= 160 else v[:160] + "…")
    if name == "mouse_move":
        bits = ["(%s, %s)" % (a.get("x"), a.get("y"))]
    if name == "mouse_click":
        bits = ["%s%s" % (a.get("button", "left"),
                          " · دبل" if a.get("double") else "")]
    if name == "replace_text":
        bits = [str(a.get("path", "")), "«%s» → «%s»" % (a.get("old", ""), a.get("new", ""))]
    if name == "render_frames":
        bits = [str(a.get("blend", "")), "فريم %s لـ %s" % (a.get("start", 1), a.get("end", 1))]
    return " — ".join(b for b in bits if b)
