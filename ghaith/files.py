"""قراءة وكتابة وتعديل الملفات، جوه مجلدات المستخدم بس.

كل كتابة بتعمل نسخة .bak قبلها، ومفيش أي مسار برّا المجلدات المسموحة.
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

TEXT_EXTS = {
    ".txt", ".md", ".py", ".js", ".ts", ".json", ".html", ".htm", ".css", ".csv",
    ".yml", ".yaml", ".ini", ".cfg", ".toml", ".xml", ".bat", ".ps1", ".sh",
    ".c", ".h", ".cpp", ".cs", ".java", ".kt", ".gd", ".gdshader", ".glsl",
    ".blend.py", ".sql", ".log", ".env", ".gitignore", ".lua", ".rb", ".php",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico"}


class FileError(Exception):
    pass


def default_roots() -> list:
    home = Path.home()
    out = []
    for name in ("Desktop", "Documents", "Downloads"):
        p = home / name
        if p.is_dir():
            out.append(p)
    if not out:
        out.append(home)
    return out


def roots(cfg: dict) -> list:
    out = list(default_roots())
    for raw in (cfg or {}).get("extra_roots", []) or []:
        p = Path(str(raw))
        if p.is_dir():
            out.append(p)
    seen, uniq = set(), []
    for p in out:
        try:
            key = str(p.resolve()).lower()
        except Exception:
            continue
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    return uniq


def allowed(path, cfg: dict) -> bool:
    try:
        target = Path(path).expanduser().resolve()
    except Exception:
        return False
    for root in roots(cfg):
        try:
            target.relative_to(root.resolve())
            return True
        except ValueError:
            continue
    return False


def _check(path, cfg: dict) -> Path:
    p = Path(str(path)).expanduser()
    if not allowed(p, cfg):
        raise FileError("المسار ده برّا المجلدات المسموحة: %s" % p)
    return p


def kind_of(path) -> str:
    ext = Path(str(path)).suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in TEXT_EXTS:
        return "text"
    return "other"


def describe(path) -> dict:
    p = Path(str(path))
    if not p.exists():
        raise FileError("الملف مش موجود: %s" % p)
    size = p.stat().st_size if p.is_file() else 0
    return {"path": str(p), "name": p.name, "size": size,
            "kind": "dir" if p.is_dir() else kind_of(p),
            "ext": p.suffix.lower()}


def read_text(path, cfg: dict, limit: int = 200_000) -> dict:
    p = _check(path, cfg)
    if not p.is_file():
        raise FileError("ده مش ملف: %s" % p)
    size = p.stat().st_size
    with open(p, "rb") as fh:
        raw = fh.read(limit + 1)
    text = raw[:limit].decode("utf-8", "replace")
    return {"path": str(p), "size": size, "text": text,
            "truncated": size > limit}


def _backup(p: Path) -> str:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak = p.with_name(p.name + ".bak-" + stamp)
    shutil.copy2(p, bak)
    return str(bak)


def write_text(path, content: str, cfg: dict, backup: bool = True) -> dict:
    p = _check(path, cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    bak = _backup(p) if (backup and p.exists()) else ""
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    return {"path": str(p), "bytes": p.stat().st_size, "bak": bak}


def replace_text(path, old: str, new: str, cfg: dict, backup: bool = True) -> dict:
    p = _check(path, cfg)
    if not p.is_file():
        raise FileError("ده مش ملف: %s" % p)
    if not old:
        raise FileError("اكتب النص القديم اللي عايز تغيره.")
    text = p.read_text(encoding="utf-8", errors="replace")
    count = text.count(old)
    if count == 0:
        raise FileError("مفيش النص ده في الملف.")
    bak = _backup(p) if backup else ""
    with open(p, "w", encoding="utf-8", newline="") as fh:
        fh.write(text.replace(old, new))
    return {"path": str(p), "count": count, "bak": bak}


def make_dir(path, cfg: dict) -> dict:
    p = _check(path, cfg)
    p.mkdir(parents=True, exist_ok=True)
    return {"path": str(p)}


def list_dir(path, cfg: dict, limit: int = 200) -> dict:
    p = _check(path, cfg)
    if not p.is_dir():
        raise FileError("ده مش فولدر: %s" % p)
    items = []
    for child in sorted(p.iterdir(), key=lambda c: (c.is_file(), c.name.lower()))[:limit]:
        try:
            size = child.stat().st_size if child.is_file() else 0
        except Exception:
            size = 0
        items.append({"name": child.name, "dir": child.is_dir(), "size": size})
    return {"path": str(p), "items": items, "count": len(items)}


def save_into(folder, name: str, data: bytes, cfg: dict) -> dict:
    """يحفظ ملف جاهز (صورة مثلاً) في فولدر اختاره المستخدم."""
    d = _check(folder, cfg)
    d.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch for ch in name if ch not in '\\/:*?"<>|').strip() or "file.bin"
    target = d / safe
    i = 1
    while target.exists():
        target = d / ("%s-%d%s" % (Path(safe).stem, i, Path(safe).suffix))
        i += 1
    with open(target, "wb") as fh:
        fh.write(data)
    return {"path": str(target), "bytes": len(data)}


def preview_change(old_text: str, new_text: str, context: int = 3) -> str:
    """ملخص بسيط للتغيير: أول سطور مختلفة من القديم والجديد."""
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    out = []
    for i in range(max(len(old_lines), len(new_lines))):
        o = old_lines[i] if i < len(old_lines) else None
        n = new_lines[i] if i < len(new_lines) else None
        if o != n:
            if o is not None:
                out.append("- " + o)
            if n is not None:
                out.append("+ " + n)
        if len(out) >= 40:
            out.append("…")
            break
    return "\n".join(out) if out else "(مفيش تغيير)"
