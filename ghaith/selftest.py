"""فحص ذاتي بيتشغل من الـexe نفسه (على ويندوز أو لينكس)."""
from __future__ import annotations

import json
import os
import platform
import sys
import tempfile
from pathlib import Path


def _check(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
    return {"name": name, "ok": bool(ok), "detail": detail}


def run(server: str = "") -> dict:
    from . import bridge, config, gateway, secret

    checks = []

    def _python():
        return True, "%s %s" % (platform.python_version(), platform.platform())

    def _frozen():
        return True, "frozen=%s exe=%s" % (bool(getattr(sys, "frozen", False)), sys.executable)

    def _tk():
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        ver = root.tk.call("info", "patchlevel")
        root.destroy()
        return True, "tk %s" % ver

    def _config_dir():
        d = config.data_dir()
        p = d / ".selftest"
        p.write_text("ok", encoding="utf-8")
        p.unlink()
        return True, str(d)

    def _secret():
        token = "ghi_selftest_1234567890"
        blob = secret.protect(token)
        back = secret.unprotect(blob)
        return back == token, "scheme=%s roundtrip=%s" % (blob.split(":")[0], back == token)

    def _detect():
        found = bridge.detect()
        return True, "blender=%s godot=%s" % (found["blender"] or "-", found["godot"] or "-")

    def _commands():
        tmp = Path(tempfile.mkdtemp(dir=str(Path.home())))
        blend = tmp / "scene.blend"
        blend.write_bytes(b"BLENDER-selftest")
        script = tmp / "job.py"
        script.write_text("print('hi')", encoding="utf-8")
        proj = tmp / "game"
        proj.mkdir()
        (proj / "project.godot").write_text("[application]\nconfig/name=\"t\"\n", encoding="utf-8")
        tools = {"blender": sys.executable, "godot": sys.executable}
        out = {}
        for action, params in (
            ("open_blend", {"blend": str(blend)}),
            ("run_script", {"script": str(script), "blend": str(blend)}),
            ("render", {"blend": str(blend), "start": 1, "end": 24, "out_dir": str(tmp / "r")}),
            ("open_godot", {"project": str(proj)}),
            ("godot_export", {"project": str(proj), "preset": "Windows Desktop",
                              "out": str(tmp / "game.exe")}),
        ):
            built = bridge.build(action, params, tools)
            assert built["argv"][0] == sys.executable, action
            assert isinstance(built["preview"], str) and built["preview"], action
            out[action] = built["argv"][1:]
        return True, out

    def _whitelist():
        tmp = Path(tempfile.mkdtemp(dir=str(Path.home())))
        blend = tmp / "x.blend"
        blend.write_bytes(b"x")
        try:
            bridge.build("open_blend", {"blend": str(blend)}, {"blender": sys.executable})
            allowed = bridge.is_allowed_path(blend)
        except bridge.BridgeError:
            allowed = bridge.is_allowed_path(blend)
        try:
            bridge.build("rm_rf", {}, {"blender": sys.executable})
            rejected = False
        except bridge.BridgeError:
            rejected = True
        return rejected, "unknown_action_rejected=%s tmp_path_allowed=%s" % (rejected, allowed)

    def _job_stream():
        from . import jobs
        lines, done = [], {}

        def on_done(code, stopped):
            done["code"] = code
            done["stopped"] = stopped

        if os.name == "nt":
            argv = [os.environ.get("COMSPEC", "cmd.exe"), "/c", "echo alpha & echo beta"]
        else:
            argv = [sys.executable, "-c", "print('alpha'); print('beta')"]
        job = jobs.Job(argv, str(Path.home()), on_line=lines.append, on_done=on_done)
        job.start()
        for _ in range(200):
            if done:
                break
            import time as _t
            _t.sleep(0.05)
        got = [ln.strip() for ln in lines if ln.strip()][:2]
        ok = done.get("code") == 0 and got == ["alpha", "beta"]
        return ok, "lines=%s code=%s" % (got, done.get("code"))

    def _config_roundtrip():
        """المفتاح بيتخزن نص عادي، بيترجع زي ما هو، وأي بلوب قديم بيترفض."""
        from . import config as c
        tmp = Path(tempfile.mkdtemp(dir=str(Path.home())))
        real_base = c.base_dir
        c.base_dir = lambda: tmp
        try:
            good = "ghi" + "A" * 40
            cfg = c.default_config()
            cfg["server"] = "https://example.invalid"
            cfg["client_key"] = good
            c.save(cfg)
            raw = (tmp / "data" / "config.json").read_text(encoding="utf-8")
            back = c.load()
            stored_plain = good in raw
            same = back["client_key"] == good
            valid = c.key_ok(back["client_key"])
            blob = "dpapi:" + "Q" * 264
            blob_rejected = not c.key_ok(blob)
            bad_cfg = dict(cfg)
            bad_cfg["client_key"] = blob
            c.save(bad_cfg)
            (tmp / "data" / "config.default.json").write_text(
                json.dumps(dict(cfg), ensure_ascii=False), encoding="utf-8")
            recovered = c.load()["client_key"] == good
            ok = stored_plain and same and valid and blob_rejected and recovered
            return ok, ("stored_plain=%s same=%s valid=%s blob_rejected=%s default_recovered=%s"
                        % (stored_plain, same, valid, blob_rejected, recovered))
        finally:
            c.base_dir = real_base

    def _health():
        if not server:
            return True, "skipped"
        h = gateway.Gateway(server, "").health()
        return bool(h.get("ok")), str(h)

    checks.append(_check("python", _python))
    checks.append(_check("frozen", _frozen))
    checks.append(_check("tkinter", _tk))
    checks.append(_check("config_dir", _config_dir))
    checks.append(_check("secret", _secret))
    checks.append(_check("detect_tools", _detect))
    checks.append(_check("command_builders", _commands))
    checks.append(_check("whitelist", _whitelist))
    checks.append(_check("job_stream", _job_stream))
    checks.append(_check("config_roundtrip", _config_roundtrip))
    checks.append(_check("gateway_health", _health))

    return {
        "ok": all(c["ok"] for c in checks),
        "version": config.VERSION,
        "platform": platform.platform(),
        "checks": checks,
    }
