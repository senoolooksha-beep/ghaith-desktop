"""فهم أوامر الأدوات من الشات.

مش بنخلي أي حد برّه الجهاز يبعت أمر. اللي بيحصل: رسالة ياسين في الشات
بتتقري محليًا هنا، ولو فيها طلب أداة واضح بنجهّز نفس الأمر المحدود اللي في
bridge، ونعرضه عليه يأكده. لو الرسالة عادية بتروح لغيث عادي.
"""
from __future__ import annotations

import re

# كلمات بتدل على إنه عايز أداة مش كلام عادي
_TRIGGER = re.compile(r"بلندر|blender|جودوت|جودو|godot", re.IGNORECASE)
_RENDER = re.compile(r"رندر|render", re.IGNORECASE)
_EXPORT = re.compile(r"اكسبورت|إكسبورت|export", re.IGNORECASE)
_OPEN = re.compile(r"افتح|شغّل|شغل|open|run", re.IGNORECASE)
_PATH = re.compile(r"([A-Za-z]:\\[^\n\r\"']+?\.(?:blend|py|exe)|[A-Za-z]:\\[^\n\r\"']+)")


def _find_path(text: str):
    m = _PATH.search(text)
    if not m:
        return ""
    return m.group(1).strip().strip('"').strip()


def detect(text: str, tools: dict):
    """يرجّع (action, params) أو None لو الرسالة مش طلب أداة."""
    if not text or not _TRIGGER.search(text):
        return None
    path = _find_path(text)
    wants_godot = bool(re.search(r"جودوت|جودو|godot", text, re.IGNORECASE))
    wants_blender = bool(re.search(r"بلندر|blender", text, re.IGNORECASE))

    if wants_godot and _EXPORT.search(text):
        preset = ""
        m = re.search(r"preset[:\s]+([\w\-\.]+)", text, re.IGNORECASE)
        if m:
            preset = m.group(1)
        return ("godot_export", {"project": path, "preset": preset})

    if wants_godot and _OPEN.search(text):
        return ("open_godot", {"project": path})

    if wants_blender and _RENDER.search(text):
        nums = re.findall(r"\d+", text)
        start = int(nums[0]) if len(nums) >= 1 else 1
        end = int(nums[1]) if len(nums) >= 2 else start
        return ("render", {"blend": path, "start": start, "end": end})

    if wants_blender and path.lower().endswith(".py"):
        return ("run_script", {"script": path})

    if wants_blender and _OPEN.search(text) and path:
        return ("open_blend", {"blend": path})

    return None
