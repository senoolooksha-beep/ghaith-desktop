"""إعدادات غيث ديسكتوب: مكان التخزين، التحميل والحفظ.

مفيش أي مفتاح أو سر جوه البرنامج نفسه. أول تشغيل بيسأل عن عنوان السيرفر
ومفتاح العميل، وبيتخزنوا محليًا على الجهاز بس.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_NAME = "GhaithDesktop"
APP_TITLE = "غيث"
VERSION = "1.1.0"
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
        "extra_roots": [],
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
    # المفتاح بيتخزن نص عادي، وبيتبعت زي ما هو. مفيش تشفير في المسار ده خالص.
    cfg["client_key"] = str(cfg.get("client_key") or "").strip()
    if not key_ok(cfg["client_key"]):
        # ملف مفتاحه بايظ أو قديم: نشوف النسخة الافتراضية اللي جوه نفس الفولدر
        for d in (base_dir() / "data", data_dir()):
            alt = d / "config.default.json"
            if alt.exists():
                try:
                    raw = json.loads(alt.read_text(encoding="utf-8"))
                    candidate = str(raw.get("client_key") or "").strip()
                    if key_ok(candidate):
                        for k in cfg:
                            if k in raw and raw[k] not in (None, "") and k != "client_key":
                                cfg[k] = raw[k]
                        cfg["client_key"] = candidate
                        break
                except Exception:
                    pass
    return cfg


def save(cfg: dict) -> None:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    out = dict(cfg)
    out["client_key"] = str(cfg.get("client_key", "") or "").strip()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def system_prompt(cfg: dict) -> str:
    name = (cfg.get("name") or "").strip() or "ياسين"
    custom = (cfg.get("system") or "").strip()
    if custom:
        return custom.replace("{name}", name)
    return DEFAULT_SYSTEM.format(name=name)


KEY_MIN = 20
KEY_MAX = 128


def key_ok(key: str) -> bool:
    """مفتاح غيث بيبدأ بـghi وطوله معقول (الطول بيختلف من مفتاح لمفتاح)."""
    key = (key or "").strip()
    return key.startswith("ghi") and KEY_MIN <= len(key) <= KEY_MAX


def is_configured(cfg: dict) -> bool:
    return bool((cfg.get("server") or "").strip() and key_ok(cfg.get("client_key")))
