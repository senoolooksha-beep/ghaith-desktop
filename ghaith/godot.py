"""بناء مشاريع جودوت 4 من نص: project.godot و مشاهد .tscn و سكربتات .gd.

كل الكتابة بتمر على files.write_text، فبتخضع لنفس حدود المجلدات المسموحة
ونفس نسخ .bak. مفيش أي تحكم في واجهة المحرر هنا: بنكتب ملفات المشروع
بالصيغة الرسمية وبعدين نفتحه في جودوت.
"""
from __future__ import annotations

from pathlib import Path

from . import files as filesmod

HEADER = """; Engine configuration file.
; بيتكتب بواسطة غيث. عدّله من محرر جودوت عادي.

config_version=5

[application]

config/name="%s"
run/main_scene="res://scenes/main.tscn"
config/features=PackedStringArray("4.7", "GL Compatibility")

[display]

window/size/viewport_width=1152
window/size/viewport_height=648
window/stretch/mode="canvas_items"

[rendering]

renderer/rendering_method="gl_compatibility"
renderer/rendering_method.mobile="gl_compatibility"
environment/defaults/default_clear_color=Color(0.08, 0.09, 0.11, 1)
"""

SCENE_2D = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://scripts/main.gd" id="1_main"]

[node name="Main" type="Node2D"]
script = ExtResource("1_main")

[node name="Title" type="Label" parent="."]
offset_left = 48.0
offset_top = 40.0
offset_right = 900.0
offset_bottom = 120.0
text = "%s"
theme_override_font_sizes/font_size = 34

[node name="Hint" type="Label" parent="."]
offset_left = 48.0
offset_top = 120.0
offset_right = 900.0
offset_bottom = 170.0
text = "المشهد ده اتعمل من غيث. عدّل براحتك."
"""

SCRIPT_2D = """extends Node2D


func _ready() -> void:
\tprint("المشروع شغال")


func _process(_delta: float) -> void:
\tpass
"""

SCENE_PLAYER = """[gd_scene load_steps=3 format=3]

[ext_resource type="Script" path="res://scripts/main.gd" id="1_main"]
[sub_resource type="RectangleShape2D" id="Shape_1"]
size = Vector2(48, 48)

[node name="Main" type="Node2D"]
script = ExtResource("1_main")

[node name="Player" type="CharacterBody2D" parent="."]
position = Vector2(576, 324)

[node name="Body" type="ColorRect" parent="Player"]
offset_left = -24.0
offset_top = -24.0
offset_right = 24.0
offset_bottom = 24.0
color = Color(0.36, 0.62, 1, 1)

[node name="Shape" type="CollisionShape2D" parent="Player"]
shape = SubResource("Shape_1")

[node name="Info" type="Label" parent="."]
offset_left = 48.0
offset_top = 40.0
offset_right = 900.0
offset_bottom = 90.0
text = "حرّك المربع بأسهم الكيبورد"
theme_override_font_sizes/font_size = 26
"""

SCRIPT_PLAYER = """extends Node2D

@export var speed := 320.0

@onready var player: CharacterBody2D = $Player


func _physics_process(_delta: float) -> void:
\tvar dir := Vector2.ZERO
\tdir.x = Input.get_axis("ui_left", "ui_right")
\tdir.y = Input.get_axis("ui_up", "ui_down")
\tplayer.velocity = dir.normalized() * speed
\tplayer.move_and_slide()
"""

SCENE_3D = """[gd_scene load_steps=3 format=3]

[ext_resource type="Script" path="res://scripts/main.gd" id="1_main"]
[sub_resource type="BoxMesh" id="Box_1"]

[node name="Main" type="Node3D"]
script = ExtResource("1_main")

[node name="Camera3D" type="Camera3D" parent="."]
transform = Transform3D(1, 0, 0, 0, 0.94, 0.34, 0, -0.34, 0.94, 0, 2.6, 6)

[node name="Sun" type="DirectionalLight3D" parent="."]
transform = Transform3D(1, 0, 0, 0, 0.7, 0.7, 0, -0.7, 0.7, 0, 6, 0)

[node name="Box" type="MeshInstance3D" parent="."]
mesh = SubResource("Box_1")
"""

SCRIPT_3D = """extends Node3D


func _process(delta: float) -> void:
\t$Box.rotate_y(delta * 0.8)
"""

TEMPLATES = {
    "2d": ("ثنائي الأبعاد فاضي", SCENE_2D, SCRIPT_2D),
    "player": ("لاعب بيتحرك بالأسهم", SCENE_PLAYER, SCRIPT_PLAYER),
    "3d": ("ثلاثي الأبعاد", SCENE_3D, SCRIPT_3D),
}


class GodotError(Exception):
    pass


def _safe_name(name: str) -> str:
    n = (name or "").strip()
    if not n:
        raise GodotError("اكتب اسم الأول.")
    bad = '<>:"/\\|?*'
    for ch in bad:
        n = n.replace(ch, "_")
    return n


def _write(path: Path, text: str, cfg) -> str:
    filesmod.write_text(str(path), text, cfg)
    return str(path)


def _tree(root: Path, limit: int = 60) -> list:
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out.append(str(p.relative_to(root)).replace("\\", "/"))
        if len(out) >= limit:
            break
    return out


def new_project(cfg, parent_dir: str, name: str, template: str = "2d") -> dict:
    """يعمل مشروع جودوت كامل جوه parent_dir/name."""
    label, scene_txt, script_txt = TEMPLATES.get(template or "2d", TEMPLATES["2d"])
    project_name = (name or "").strip() or "مشروع جودوت"
    slug = _safe_name(project_name)

    base = Path(str(parent_dir or "")).expanduser()
    if not str(parent_dir or "").strip():
        try:
            base = filesmod.default_roots()[0]
        except Exception:
            base = Path.home()
    root = base / slug
    if not filesmod.allowed(str(root), cfg):
        raise GodotError("المسار ده برّا المجلدات المسموحة: %s" % root)
    if root.exists() and any(root.iterdir()):
        raise GodotError("الفولدر ده مش فاضي: %s" % root)

    filesmod.make_dir(str(root), cfg)
    filesmod.make_dir(str(root / "scenes"), cfg)
    filesmod.make_dir(str(root / "scripts"), cfg)

    written = []
    written.append(_write(root / "project.godot", HEADER % project_name, cfg))
    written.append(_write(root / "scenes" / "main.tscn",
                          scene_txt % project_name if "%s" in scene_txt else scene_txt, cfg))
    written.append(_write(root / "scripts" / "main.gd", script_txt, cfg))
    written.append(_write(root / "README.txt",
                          "مشروع جودوت: %s\nالقالب: %s\nافتح الفولدر من جودوت أو دوس "
                          "«افتح مشروع جودوت» في غيث.\n" % (project_name, label), cfg))
    return {"dir": str(root), "name": project_name, "template": label,
            "files": written, "tree": _tree(root)}


def add_scene(cfg, project: str, name: str) -> dict:
    """يضيف مشهد .tscn جديد للمشروع."""
    root = Path(str(project or "")).expanduser()
    if not (root / "project.godot").is_file():
        raise GodotError("مفيش مشروع جودوت في المسار ده: %s" % root)
    if not filesmod.allowed(str(root), cfg):
        raise GodotError("المسار ده برّا المجلدات المسموحة: %s" % root)
    slug = _safe_name(name).replace(" ", "_")
    filesmod.make_dir(str(root / "scenes"), cfg)
    path = root / "scenes" / ("%s.tscn" % slug)
    body = """[gd_scene format=3]

[node name="%s" type="Node2D"]
""" % (name or slug)
    _write(path, body, cfg)
    return {"path": str(path), "tree": _tree(root)}


def add_script(cfg, project: str, name: str, body: str = "") -> dict:
    """يضيف سكربت .gd جديد للمشروع."""
    root = Path(str(project or "")).expanduser()
    if not (root / "project.godot").is_file():
        raise GodotError("مفيش مشروع جودوت في المسار ده: %s" % root)
    if not filesmod.allowed(str(root), cfg):
        raise GodotError("المسار ده برّا المجلدات المسموحة: %s" % root)
    slug = _safe_name(name).replace(" ", "_")
    if slug.endswith(".gd"):
        slug = slug[:-3]
    filesmod.make_dir(str(root / "scripts"), cfg)
    path = root / "scripts" / ("%s.gd" % slug)
    text = body.strip() or ("extends Node2D\n\n\nfunc _ready() -> void:\n\tprint(\"%s\")\n"
                            % (name or slug))
    _write(path, text + ("\n" if not text.endswith("\n") else ""), cfg)
    return {"path": str(path), "tree": _tree(root)}


def tree_of(project: str) -> list:
    root = Path(str(project or "")).expanduser()
    return _tree(root) if root.is_dir() else []
