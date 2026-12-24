"""نقطة تشغيل غيث ديسكتوب."""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback


def _selftest(out_path: str = "", server: str = "") -> int:
    from ghaith import selftest

    result = selftest.run(server=server)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if out_path:
        try:
            with open(out_path, "w", encoding="utf-8") as fh:
                fh.write(payload)
        except Exception:
            pass
    try:
        sys.stdout.write(payload + "\n")
        sys.stdout.flush()
    except Exception:
        pass
    return 0 if result.get("ok") else 1


def _gui(demo: bool, autoclose: int, out_path: str, demo_action: str = "",
         demo_run: bool = False, demo_pc: str = "", demo_files: bool = False,
         demo_tool: bool = False) -> int:
    from ghaith import config, ui

    cfg = config.load()
    app = ui.GhaithApp(cfg, demo=demo, autoclose_ms=autoclose, demo_action=demo_action,
                       demo_run=demo_run, demo_pc=demo_pc, demo_files=demo_files,
                       demo_tool=demo_tool)
    if out_path:
        try:
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump({"started": True, "title": app.title(),
                           "geometry": app.winfo_width().__str__() + "x" + app.winfo_height().__str__(),
                           "tk": app.tk.call("info", "patchlevel")}, fh, ensure_ascii=False)
        except Exception:
            pass
    app.mainloop()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="GhaithDesktop", add_help=True)
    ap.add_argument("--selftest", action="store_true", help="فحص سريع من غير واجهة")
    ap.add_argument("--out", default="", help="ملف تكتب فيه نتيجة الفحص")
    ap.add_argument("--server", default="", help="سيرفر للفحص")
    ap.add_argument("--demo", action="store_true", help="واجهة بمحادثة تجريبية")
    ap.add_argument("--autoclose", type=int, default=0, help="يقفل بعد كذا مللي ثانية")
    ap.add_argument("--demo-action", default="", help="يفتح نافذة تأكيد أمر للتجربة")
    ap.add_argument("--demo-run", action="store_true", help="يشغّل أمر تجريبي ويبعت مخرجاته")
    ap.add_argument("--demo-pc", default="", help="يفتح حوار حركة كمبيوتر للتجربة")
    ap.add_argument("--demo-files", action="store_true", help="يفتح حوار تعديل ملف للتجربة")
    ap.add_argument("--demo-tool", action="store_true", help="يعرض نافذة تأكيد أداة الموديل")
    args = ap.parse_args(argv)

    if args.selftest:
        return _selftest(args.out, args.server)

    try:
        return _gui(args.demo, args.autoclose, args.out, args.demo_action, args.demo_run,
                    args.demo_pc, args.demo_files, args.demo_tool)
    except Exception:
        detail = traceback.format_exc()
        try:
            from ghaith import config as cfgmod
            err_file = cfgmod.data_dir() / "last-crash.txt"
            err_file.write_text(detail, encoding="utf-8")
        except Exception:
            pass
        try:
            import tkinter.messagebox as mb
            mb.showerror("غيث", "حصل خطأ في التشغيل:\n\n" + detail[-800:])
        except Exception:
            pass
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
