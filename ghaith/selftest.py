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
            good = "ghi" + "A" * 39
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

    def _pc_api():
        from . import pc
        if not pc.IS_WINDOWS:
            return True, "skipped (not windows)"
        w, h = pc.screen_size()
        x, y = pc.move(12, 12)
        return (w > 0 and h > 0 and (x, y) == (12, 12),
                "screen=%dx%d cursor=%s" % (w, h, (x, y)))

    def _screenshot():
        from . import pc, config
        if not pc.IS_WINDOWS:
            return True, "skipped (not windows)"
        out = str(config.data_dir() / "selftest-shot.png")
        info = pc.grab_screen(out)
        head = open(out, "rb").read(8)
        ok = head[:4] == b"\x89PNG" and info["bytes"] > 2000
        return ok, "%dx%d %d bytes" % (info["width"], info["height"], info["bytes"])

    def _file_ops():
        from . import files
        tmp = Path(tempfile.mkdtemp(dir=str(Path.home())))
        cfg = {"extra_roots": [str(tmp)]}
        p = tmp / "a.txt"
        files.write_text(str(p), "سطر أول\nالأحمر\n", cfg)
        first = files.read_text(str(p), cfg)["text"]
        info = files.replace_text(str(p), "الأحمر", "الأزرق", cfg)
        after = p.read_text(encoding="utf-8")
        baks = list(tmp.glob("a.txt.bak-*"))
        files.make_dir(str(tmp / "sub"), cfg)
        listing = files.list_dir(str(tmp), cfg)
        outside = "/etc/hosts" if os.name != "nt" else "C:\\Windows\\System32\\drivers\\etc\\hosts"
        blocked = not files.allowed(outside, cfg)
        ok = ("الأحمر" in first and "الأزرق" in after and info["count"] == 1
              and len(baks) == 1 and listing["count"] >= 2 and blocked)
        return ok, ("replace=%s bak=%d entries=%d outside_blocked=%s"
                    % ("الأزرق" in after, len(baks), listing["count"], blocked))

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
    checks.append(_check("pc_api", _pc_api))
    checks.append(_check("screenshot", _screenshot))
    checks.append(_check("file_ops", _file_ops))
    def _router():
        import tempfile
        from pathlib import Path
        from . import router
        base = Path(tempfile.mkdtemp())
        (base / "notes.txt").write_text("x", encoding="utf-8")
        proj = base / "مشروع المدرسة"
        proj.mkdir()
        (proj / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        cfg = {"extra_roots": [str(base)]}
        cases = [("صوّر الشاشة", "shot"), ("دوس كليك يمين", "click"),
                 ("اقرا ملف notes.txt", "read"),
                 ("افتح مشروع جودوت بتاع المدرسة", "open_godot"),
                 ("اعمل مشروع جودوت جديد اسمه لعبة", "godot_new"),
                 ("ايه الاخبار النهاردة", None)]
        got = {}
        for text, want in cases:
            r = router.detect(text, {}, cfg)
            key = None if not r else (r.get("which") or r.get("action"))
            got[text] = key
            if key != want:
                return False, "«%s» → %s (المتوقع %s)" % (text, key, want)
        return True, got

    checks.append(_check("router", _router))

    def _router_long():
        from . import router
        prompt = (
            "عايز أعمل لعبة بسيطة في جودوت اسمها القطة الشقية.\n\n"
            "## الفكرة\n"
            "لاعب بيتحرك بالأسهم ويجمع نجوم، وكل ما يجمع 5 نجوم يزود السرعة.\n"
            "- شاشة بداية فيها اسم اللعبة وزرار ابدأ\n"
            "- صوت بسيط لما يجمع نجمة\n"
            "- عداد نقاط فوق\n\n"
            "## الشكل\n"
            "خلفية داكنة، والنجوم صفرا. عايز الكود يكون مقسوم على سكربتات صغيرة.\n"
            "بعدين عايز أعرف إزاي أضيف مراحل، ودوس كليك مش مهم هنا.\n"
        )
        hit = router.detect(prompt, {}, {})
        if hit is not None:
            return False, "رسالة طويلة اتقرت كأمر: %s" % (hit.get("label"),)
        short = router.detect("دوس كليك", {}, {})
        if not short or short.get("which") != "click":
            return False, "الأمر القصير بقى مش بيتفهم: %r" % (short,)
        question = router.detect("دوس كليك إزاي؟", {}, {})
        if question is not None:
            return False, "سؤال اتحوّل لأمر: %s" % (question.get("label"),)
        return True, "long=%d chars → chat · short → click · question → chat" % len(prompt)

    checks.append(_check("router_long_prompt", _router_long))

    def _godot():
        import tempfile
        from pathlib import Path
        from . import godot
        base = Path(tempfile.mkdtemp())
        cfg = {"extra_roots": [str(base)]}
        info = godot.new_project(cfg, str(base), "لعبة تجربة", "player")
        root = Path(info["dir"])
        cfg_txt = (root / "project.godot").read_text(encoding="utf-8")
        scene = (root / "scenes" / "main.tscn").read_text(encoding="utf-8")
        script = (root / "scripts" / "main.gd").read_text(encoding="utf-8")
        ok = ("config_version=5" in cfg_txt and "4.7" in cfg_txt
              and "gd_scene" in scene and "CharacterBody2D" in scene
              and "extends Node2D" in script)
        return ok, "files=%d tree=%s" % (len(info["files"]), info["tree"])

    checks.append(_check("godot_project", _godot))

    def _tools_schema():
        from . import tools as toolset
        clean = gateway.Gateway.clean_tools(toolset.TOOLS)
        names = [t["name"] for t in clean]
        missing = [n for n in toolset.LABELS if n not in names]
        ok = (len(clean) == len(toolset.TOOLS) and not missing
              and all(t["description"] for t in clean))
        return ok, "tools=%d missing=%s" % (len(clean), missing)

    checks.append(_check("tools_schema", _tools_schema))

    def _tools_live():
        from . import tools as toolset
        cfg = config.load()
        if not config.key_ok(cfg.get("client_key", "")):
            return True, "skipped (مفيش مفتاح في البيلد ده)"
        gw = gateway.Gateway(cfg.get("server", "") or server, cfg.get("client_key", ""))
        out = gw.chat("خد صورة للشاشة", [], "", None, None, tools=toolset.TOOLS)
        if isinstance(out, gateway.ToolCalls):
            c = out.calls[0]
            res = {"id": c["id"], "name": c["name"], "args": c["args"],
                   "thought_signature": c["thought_signature"],
                   "result": {"ok": True, "output": "screenshot shown"}}
            ans = gw.chat("", [], "", None, None, tools=toolset.TOOLS, tool_results=[res])
            return isinstance(ans, str) and bool(ans.strip()), "call=%s answer=%s" % (
                c["name"], (ans if isinstance(ans, str) else "")[:80])
        return isinstance(out, str) and bool(out.strip()), "text-only: %s" % str(out)[:80]

    checks.append(_check("tools_live", _tools_live))

    checks.append(_check("gateway_health", _health))

    return {
        "ok": all(c["ok"] for c in checks),
        "version": config.VERSION,
        "platform": platform.platform(),
        "checks": checks,
    }
