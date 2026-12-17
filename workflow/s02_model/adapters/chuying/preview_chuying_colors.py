# -*- coding: utf-8 -*-
"""在 Blender 内存里做「简单颜色换装」预览, 验证角色整体配色。

不写 .blend、不写贴图文件、不改动几何:
  给每个含 `mmd_base_tex` 的材质串入两个调色节点
      mmd_base_tex.Color -> Hue/Sat/Value -> MixRGB(MULTIPLY 染色) -> 原下游
  Hue/Sat 负责微调, MixRGB(MIX) 把颜色按 Fac 插值到目标色 ——
  纯白衣服没有色相, 单转 Hue 染不上, 靠这一步换装。之后只改节点参数。
  全部改动只存在于本次 headless 会话内存里, 退出即恢复。

渲染: active camera, Blender abs frame 958 (≈ UE frame 900, 全身构图)
输出: Saved/MV/Log/<YYYYMMDD>/color_preview/*.png + presets.json

运行:
  blender.exe -b "Assets/mv/pro/mv_最初的声音_SourMiku.blend" ^
    --python "Scripts/MV/workflow/s02_model/adapters/chuying/preview_chuying_colors.py"

可选环境变量:
  MV_COLOR_FRAME     预览帧 (默认 958)
  MV_COLOR_PERCENT   分辨率百分比 (默认 25 -> 960x540)
  MV_COLOR_OUT       输出目录
"""
import json
import os
import time

import bpy

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import sys
_mv = os.path.dirname(_SETUP)
if _mv not in sys.path:
    sys.path.insert(0, _mv)
import mv_log
OUT_DIR = os.environ.get("MV_COLOR_OUT") or os.path.join(
    mv_log.log_dir(stage="s02_model"), "color_preview")
FRAME = int(os.environ.get("MV_COLOR_FRAME", "958"))
PERCENT = int(os.environ.get("MV_COLOR_PERCENT", "25"))

# 材质 -> 配色分组。服装/头发/皮肤/眼睛分开调, 配件(眼镜)默认不动。
MAT_GROUP = {
    "SourMiku-髮": "hair", "SourMiku-髮影": "hair",
    "SourMiku-白": "dress", "SourMiku-pants": "dress",
    "SourMiku-01": "dress", "SourMiku-body": "skin",
    "SourMiku-face": "skin",
    "SourMiku-绿裙": "green", "SourMiku-绿": "green",
    "SourMiku-绿光": "green",
    "SourMiku-红": "red", "SourMiku-Red_Light": "red",
    "SourMiku-目": "eyes", "SourMiku-瞳": "eyes",
    "SourMiku-HL": "eyes", "SourMiku-涙": "eyes",
    "SourMiku-メガネ": "glasses", "SourMiku-镜片": "glasses",
}

# (Hue, Saturation, Value, tint RGB, tint_strength)
# Hue 0.5 = 原色相; Sat/Value 1.0 = 原样;
# tint 是目标色, strength 是插值比例; 0 时不染色。
# 眼睛保持原粉/肤色不动色相(Hue 0.5), 否则旋转后容易变成违和的绿眼。
NEUTRAL = (0.5, 1.0, 1.0, (1.0, 1.0, 1.0), 0.0)
PRESETS = [
    ("00_original", {}),
    ("01_sakura", {
        "hair": (0.50, 1.00, 1.00, (1.00, 0.60, 0.74), 0.62),
        "dress": (0.50, 1.00, 1.00, (1.00, 0.80, 0.86), 0.42),
        "green": (0.50, 1.00, 1.00, (1.00, 0.64, 0.78), 0.62),
        "red": (0.50, 1.00, 1.00, (1.00, 0.72, 0.74), 0.35),
        "skin": (0.50, 1.00, 1.00, (1.00, 0.95, 0.97), 0.10),
        "eyes": (0.50, 1.00, 1.00, (1.00, 0.90, 0.95), 0.12),
    }),
    ("02_midnight", {
        "hair": (0.50, 1.00, 0.88, (0.26, 0.36, 0.86), 0.72),
        "dress": (0.50, 1.00, 0.98, (0.60, 0.70, 1.00), 0.52),
        "green": (0.50, 1.00, 0.95, (0.30, 0.46, 0.95), 0.68),
        "red": (0.50, 1.05, 1.05, (1.00, 0.78, 0.28), 0.68),
        "skin": (0.50, 1.00, 1.00, (0.88, 0.92, 1.00), 0.16),
        "eyes": (0.50, 1.05, 1.00, (1.00, 0.82, 0.42), 0.45),
    }),
    ("03_mint", {
        "hair": (0.50, 1.00, 1.00, (0.42, 0.95, 0.78), 0.58),
        "dress": (0.50, 1.00, 1.00, (0.86, 1.00, 0.92), 0.36),
        "green": (0.50, 1.00, 1.00, (0.34, 0.95, 0.64), 0.62),
        "red": (0.50, 1.00, 1.00, (0.84, 0.54, 1.00), 0.62),
        "skin": (0.50, 1.00, 1.00, (0.98, 1.00, 0.98), 0.10),
        "eyes": (0.50, 1.00, 1.00, (0.82, 0.62, 1.00), 0.42),
    }),
]

LINES = []


def log(msg):
    LINES.append(str(msg))
    print("[MVCOLOR] %s" % msg)


def install_swap_nodes():
    """在 mmd_base_tex.Color 的所有出边后串 HueSat + Multiply 染色节点。"""
    made = {}
    for mat in bpy.data.materials:
        if not (mat.use_nodes and mat.node_tree):
            continue
        nt = mat.node_tree
        tex = nt.nodes.get("mmd_base_tex")
        if tex is None:
            continue
        targets = [l.to_socket for l in list(nt.links)
                   if l.from_node == tex and l.from_socket.name == "Color"]
        if not targets:
            continue
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "MV_ColorSwap"
        hsv.label = "MV Color Swap (preview only)"
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.name = "MV_ColorTint"
        mix.label = "MV Tint (preview only)"
        mix.blend_type = "MIX"
        nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], mix.inputs[1])
        for s in targets:
            nt.links.new(mix.outputs[0], s)
        made[mat.name] = (hsv, mix)
    return made


def apply_preset(nodes, preset):
    for mat_name, (hsv, mix) in nodes.items():
        h, s, v, tint, strength = preset.get(
            MAT_GROUP.get(mat_name), NEUTRAL)
        for key, value in (("Hue", h), ("Saturation", s),
                           ("Value", v), ("Fac", 1.0)):
            sock = hsv.inputs.get(key)
            if sock is not None:
                sock.default_value = value
        mix.inputs[0].default_value = strength
        mix.inputs[2].default_value = (*tint, 1.0)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    scene = bpy.context.scene
    scene.frame_set(FRAME)
    scene.render.resolution_percentage = PERCENT
    try:
        scene.eevee.taa_render_samples = 16
    except Exception:
        pass
    scene.render.image_settings.file_format = "PNG"
    log("engine=%s frame=%d res=%dx%d@%d%% camera=%s" %
        (scene.render.engine, FRAME, scene.render.resolution_x,
         scene.render.resolution_y, PERCENT,
         scene.camera.name if scene.camera else None))

    nodes = install_swap_nodes()
    log("swap nodes installed: %d / %d materials" %
        (len(nodes), len(bpy.data.materials)))
    if len(nodes) < 10:
        raise RuntimeError("调色节点覆盖太少, 材质结构可能有变")

    report = {"frame": FRAME, "out_dir": OUT_DIR,
              "groups": MAT_GROUP, "presets": []}
    for label, preset in PRESETS:
        apply_preset(nodes, preset)
        scene.render.filepath = os.path.join(OUT_DIR, label)
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        png = scene.render.filepath + ".png"
        ok = os.path.isfile(png)
        log("%s -> %s ok=%s %.1fs" %
            (label, png, ok, time.time() - t0))
        report["presets"].append({
            "name": label, "params": preset, "png": png, "ok": ok})
    with open(os.path.join(OUT_DIR, "presets.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    log("DONE (blend file untouched)")


try:
    main()
except Exception as e:
    import traceback
    log("ERROR: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    rep = os.path.join(OUT_DIR, "preview_result.txt")
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(rep, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print("[MVCOLOR] report -> %s" % rep)
