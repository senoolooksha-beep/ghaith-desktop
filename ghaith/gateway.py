"""الاتصال بسيرفر غيث (PythonAnywhere).

العقد اللي بنستخدمه:
  GET  /health              -> {"ok": true, ...}
  POST /chat                -> {"reply": "..."} أو {"error": "..."}
  POST /chat/stream         -> نص خام أو SSE فيه {"delta": "..."} و{"done": true}
كلها بترويسة Authorization: Bearer <مفتاح العميل>.
"""
from __future__ import annotations

import base64
import json
import threading
import urllib.error
import urllib.request

UA = "GhaithDesktop/1.0 (+windows)"


class GatewayError(Exception):
    """خطأ مفهوم للمستخدم."""


class Cancelled(GatewayError):
    pass


def _friendly_status(status: int, body: str) -> str:
    if status == 401:
        return "المفتاح مش مقبول. افتح الإعدادات ودوس «اختبر المفتاح»."
    if status == 403:
        return "الحساب مش مسموح له بالمفتاح ده."
    if status == 404:
        return "المسار مش موجود على السيرفر. اتأكد من عنوان السيرفر."
    if status == 413:
        return "الرسالة طويلة أوي."
    if status == 429:
        return "طلبات كتير بسرعة. استنى شوية وجرب تاني."
    if status >= 500:
        return "السيرفر وقع وهو بيرد. جرب تاني بعد شوية."
    try:
        data = json.loads(body)
        if isinstance(data, dict) and data.get("error"):
            return str(data["error"])
    except Exception:
        pass
    return "الطلب ما اتنفذش (كود %s)." % status


class Gateway:
    def __init__(self, server: str, key: str, timeout: int = 150):
        self.server = (server or "").strip().rstrip("/")
        self.key = (key or "").strip()
        self.timeout = timeout

    # ------------------------------------------------------------------ basic
    def _headers(self, json_body: bool) -> dict:
        h = {"User-Agent": UA, "Accept": "application/json, text/event-stream"}
        if json_body:
            h["Content-Type"] = "application/json; charset=utf-8"
        # مفتاح العميل بيتبعت في X-Client-Key بس. لو اتبعت معاه Authorization
        # السيرفر بيحاول يفكه توكن جلسة ويرفض الطلب.
        if self.key:
            h["X-Client-Key"] = self.key
        return h

    def health(self, timeout: int = 20) -> dict:
        if not self.server:
            raise GatewayError("مفيش عنوان سيرفر محفوظ.")
        req = urllib.request.Request(self.server + "/health", headers=self._headers(False))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace") or "{}")
        except urllib.error.HTTPError as e:
            raise GatewayError(_friendly_status(e.code, e.read().decode("utf-8", "replace")))
        except urllib.error.URLError as e:
            raise GatewayError("مش قادر أوصل للسيرفر: %s" % getattr(e, "reason", e))
        except Exception as e:
            raise GatewayError("مش قادر أوصل للسيرفر: %s" % e)

    def describe_key(self) -> str:
        """وصف المفتاح اللي بيتبعت فعلاً، من غير ما يظهر كله."""
        k = self.key or ""
        return "X-Client-Key · %d حرف · آخره %s" % (len(k), k[-4:] if len(k) >= 4 else "----")

    MAX_TEXT = 8000
    MAX_IMAGE = 4 * 1024 * 1024

    @staticmethod
    def image_payload(path: str) -> dict:
        """صورة جاهزة للإرسال: base64 خام + نوعها."""
        with open(path, "rb") as fh:
            raw = fh.read(Gateway.MAX_IMAGE + 1)
        if len(raw) > Gateway.MAX_IMAGE:
            raise GatewayError("الصورة أكبر من 4 ميجا. صغّرها الأول.")
        low = path.lower()
        if low.endswith(".png"):
            mime = "image/png"
        elif low.endswith((".jpg", ".jpeg")):
            mime = "image/jpeg"
        elif low.endswith(".webp"):
            mime = "image/webp"
        elif low.endswith(".gif"):
            mime = "image/gif"
        elif low.endswith(".bmp"):
            mime = "image/bmp"
        else:
            mime = "image/png"
        return {"data": base64.b64encode(raw).decode("ascii"), "mime": mime}

    def quick_check(self) -> str:
        """يتأكد إن المفتاح شغال برد حقيقي قصير. بيرفع GatewayError لو مش مقبول."""
        payload = {"message": "اختبار", "history": [], "system": "رد بكلمة واحدة: تم"}
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return self._post_chat("/chat", data, None, None)

    # ------------------------------------------------------------------- chat
    def chat(
        self,
        message: str,
        history=None,
        system: str = "",
        on_delta=None,
        cancel: "threading.Event|None" = None,
        image: dict = None,
    ) -> str:
        payload = {
            "message": (message or "")[:self.MAX_TEXT],
            "history": list(history or []),
            "system": system or "",
        }
        if image:
            # الصور بتروح على /chat بس، لأن /chat/stream بيتجاهلها
            payload["image"] = {"data": image.get("data", ""),
                                "mime": image.get("mime", "image/png")}
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            if cancel is not None and cancel.is_set():
                raise Cancelled("اتلغى")
            return self._post_chat("/chat", data, None, cancel)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        # بنجرب المسار المتدفق الأول، ولو مش موجود على السيرفر بنرجع للمسار العادي.
        for path in ("/chat/stream", "/chat"):
            if cancel is not None and cancel.is_set():
                raise Cancelled("اتلغى")
            try:
                return self._post_chat(path, data, on_delta, cancel)
            except _NoSuchRoute:
                continue
        raise GatewayError("السيرفر مش فيه مسار شات معروف.")

    def _post_chat(self, path, data, on_delta, cancel) -> str:
        req = urllib.request.Request(
            self.server + path, data=data, headers=self._headers(True), method="POST"
        )
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (404, 405, 415, 501):
                raise _NoSuchRoute()
            raise GatewayError(_friendly_status(e.code, body))
        except urllib.error.URLError as e:
            raise GatewayError("مش قادر أوصل للسيرفر. اتأكد من النت: %s" % getattr(e, "reason", e))

        try:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "json" in ctype and "event-stream" not in ctype:
                body = resp.read().decode("utf-8", "replace")
                return self._from_json(body)
            return self._read_stream(resp, ctype, on_delta, cancel)
        finally:
            try:
                resp.close()
            except Exception:
                pass

    @staticmethod
    def _from_json(body: str) -> str:
        try:
            data = json.loads(body)
        except Exception:
            raise GatewayError("رد السيرفر مش مفهوم.")
        if isinstance(data, dict):
            if data.get("error"):
                raise GatewayError(str(data["error"]))
            reply = data.get("reply") or data.get("text") or ""
            if reply:
                return str(reply)
        raise GatewayError("السيرفر رجّع رد فاضي.")

    def _read_stream(self, resp, ctype, on_delta, cancel) -> str:
        sse = "event-stream" in ctype
        buf = ""
        parts = []
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled("اتلغى")
            chunk = resp.read(512)
            if not chunk:
                break
            piece = chunk.decode("utf-8", "replace")
            if not sse:
                parts.append(piece)
                if on_delta:
                    on_delta(piece)
                continue
            buf += piece
            while "\n\n" in buf:
                frame, buf = buf.split("\n\n", 1)
                line = None
                for raw in frame.split("\n"):
                    if raw.startswith("data:"):
                        line = raw[5:].strip()
                        break
                if line is None:
                    continue
                if line in ("[DONE]", "done"):
                    return "".join(parts)
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("error"):
                    raise GatewayError(str(obj["error"]))
                delta = obj.get("delta") or obj.get("text") or ""
                if delta:
                    parts.append(delta)
                    if on_delta:
                        on_delta(delta)
                if obj.get("done"):
                    return "".join(parts)
        if buf.strip():
            # آخر جزء SSE من غير سطر فاضي في الآخر
            for raw in buf.split("\n"):
                if raw.startswith("data:"):
                    try:
                        obj = json.loads(raw[5:].strip())
                        if isinstance(obj, dict) and obj.get("delta"):
                            parts.append(obj["delta"])
                            if on_delta:
                                on_delta(obj["delta"])
                    except Exception:
                        pass
        text = "".join(parts)
        if not text.strip():
            raise GatewayError("السيرفر قفل الرد من غير نص.")
        return text


class _NoSuchRoute(GatewayError):
    pass
