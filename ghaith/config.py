"""إعدادات غيث ديسكتوب: مكان التخزين، التحميل والحفظ.

مفيش أي مفتاح أو سر جوه البرنامج نفسه. أول تشغيل بيسأل عن عنوان السيرفر
ومفتاح العميل، وبيتخزنوا محليًا على الجهاز بس.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import secret

APP_NAME = "GhaithDesktop"
APP_TITLE = "غيث"
VERSION = "1.0.4"
DEFAULT_SERVER = "https://senoo99000.pythonanywhere.com"

DEFAULT_SYSTEM = (
    "انت غيث، المساعد الشخصي بتاع {name}. اتكلم مصري بسيط وودود ومختصر، "
    "من غير فصحى متكلفة ومن غير مقدمات. ساعد في الكود والتصميم والشغل اليومي، "
    "ولو مش متأكد من حاجة قول مش متأكد بدل ما تخمن. "
    "انت دلوقتي شغال كنسخة سطح المكتب على جهاز {name} بنفسه، وجنبك لوحة أدوات "
    "بتشغّل بلندر وجودوت بأوامر محددة بيعملها {name} بنفسه بضغطة تأكيد."
)


def base_dir() -> Path:
    """مجلد البرنامج: جنب الـexe لو متجمّع، أو جذر المشروع في التطوير."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """مكان الإعدادات. قابل للتنقل جنب الـexe، وإلا في مجلد المستخدم."""
    portable = base_dir() / "data"
    try:
        portable.mkdir(parents=True, exist_ok=True)
        probe = portable / ".write-test"
        probe.write_text("1", encoding="utf-8")
        probe.unlink()
        return portable
    except Exception:
        pass
    root = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(root) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def config_file() -> Path:
    return data_dir() / "config.json"


def default_config() -> dict:
    return {
        "server": DEFAULT_SERVER,
        "client_key": "",
        "name": "",
        "system": "",
        "last_tools": {},
    }


def _candidate_files() -> list:
    """ملف الإعدادات جنب البرنامج الأول، وبعدين مكان التخزين الافتراضي."""
    out = []
    for d in (base_dir() / "data", data_dir()):
        f = d / "config.json"
        if f not in out:
            out.append(f)
    return out


def used_config_path():
    """الملف اللي البرنامج بيقرا منه فعلاً دلوقتي (أو اللي هيكتب فيه)."""
    for f in _candidate_files():
        if f.exists():
            return f
    return data_dir() / "config.json"


def load() -> dict:
    cfg = default_config()
    path = next((f for f in _candidate_files() if f.exists()), None)
    if path is not None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in cfg:
                    if k in raw and raw[k] not in (None, ""):
                        cfg[k] = raw[k]
        except Exception:
            pass
    # المفتاح بيتخزن مشفّر على القرص، وبيفضل مقروء في الذاكرة عشان يتستخدم
    # في الطلبات. قبل كده كان بيتقرا مشفّر وبيتبعت للسيرفر كده، فبيرجع 401.
    cfg["client_key"] = secret.unprotect(cfg.get("client_key", ""))
    return cfg


def save(cfg: dict) -> None:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    out = dict(cfg)
    out["client_key"] = secret.protect(cfg.get("client_key", ""))
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def system_prompt(cfg: dict) -> str:
    name = (cfg.get("name") or "").strip() or "ياسين"
    custom = (cfg.get("system") or "").strip()
    if custom:
        return custom.replace("{name}", name)
    return DEFAULT_SYSTEM.format(name=name)


def is_configured(cfg: dict) -> bool:
    return bool((cfg.get("server") or "").strip() and (cfg.get("client_key") or "").strip())
