"""حماية المفتاح المحفوظ.

على ويندوز بنستخدم DPAPI (CryptProtectData) يعني المفتاح مش بيتقرا غير
على نفس حساب ويندوز اللي حفظه. على أي نظام تاني بنحفظه مُعمّى بـbase64
عشان الاختبارات المحلية بس.
"""
from __future__ import annotations

import base64
import ctypes
import os
import sys
from ctypes import wintypes

_IS_WINDOWS = os.name == "nt"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _read_blob(blob: "_Blob") -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def protect(text: str) -> str:
    """يرجّع نص آمن للتخزين."""
    if not text:
        return ""
    raw = text.encode("utf-8")
    if not _IS_WINDOWS:
        return "b64:" + base64.b64encode(raw).decode("ascii")
    try:
        in_blob, _keep = _blob(raw)
        out_blob = _Blob()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(in_blob), "ghaith", None, None, None, 0, ctypes.byref(out_blob)
        )
        if not ok:
            raise OSError("CryptProtectData failed")
        return "dpapi:" + base64.b64encode(_read_blob(out_blob)).decode("ascii")
    except Exception:
        return "b64:" + base64.b64encode(raw).decode("ascii")


def unprotect(stored: str) -> str:
    if not stored:
        return ""
    try:
        if stored.startswith("dpapi:"):
            if not _IS_WINDOWS:
                return ""
            raw = base64.b64decode(stored[6:])
            in_blob, _keep = _blob(raw)
            out_blob = _Blob()
            ok = ctypes.windll.crypt32.CryptUnprotectData(
                ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
            )
            if not ok:
                return ""
            return _read_blob(out_blob).decode("utf-8", "replace")
        if stored.startswith("b64:"):
            return base64.b64decode(stored[4:]).decode("utf-8", "replace")
    except Exception:
        return ""
    return stored


def mask(text: str, keep: int = 4) -> str:
    """عرض آمن للمفتاح في الواجهة: أول أربع حروف وبعده نجوم."""
    text = text or ""
    if len(text) <= keep:
        return "*" * len(text)
    return text[:keep] + "•" * 8
