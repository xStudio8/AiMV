# -*- coding: utf-8 -*-
"""把选定的整体配色固化成「按材质分组的改色贴图 + .blend 副本」。

为什么生成贴图而不是只在 .blend 里插调色节点:
  UE 侧 FBX 导入只认贴图, 不认 Blender 节点; 只有把颜色写进贴图,
  换装才能同时进 Blender 和 UE。W-edit.png 被 7 个材质共用, 所以
  每个材质各生成一张自己的改色贴图, 复刻预览里的分组配色。

产物 (源 .blend 与源贴图都不改):
  Assets/mv/pro/lib/char/SourMiku/outfit_<preset>/<材质名>.png   改色贴图
  Assets/mv/pro/lib/char/SourMiku/outfit_<preset>/recolor_map.json
  Assets/mv/pro/lib/char/SourMiku/outfit_<preset>/preview.png    自检预览帧
  Assets/mv/pro/最初的声音_5.2_<preset>.blend                换装副本
报告: Saved/MV/Log/<YYYYMMDD>/ChuyingOutfitApply_result.txt

运行:
  blender.exe -b "Assets/mv/pro/mv_最初的声音_SourMiku.blend" ^
    --python "Scripts/MV/workflow/s02_model/adapters/chuying/apply_chuying_outfit.py"
环境变量:
  MV_OUTFIT_PRESET  night(默认) | sakura | mint
"""
import json
import os
import sys
import time

import bpy

try:
    import numpy as np
except Exception as e:
    raise RuntimeError("Blender 内置 numpy 不可用: %r" % e)

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))))
if os.environ.get("MV_PROJECT_ROOT"):
    _ROOT = os.path.abspath(os.environ["MV_PROJECT_ROOT"])
_BLEND_DIR = os.path.join(_ROOT, "Assets", "mv", "pro")
_PRESET_DIR = os.path.join(_BLEND_DIR, "lib", "char", "SourMiku")
_SETUP = os.path.join(_ROOT, "Scripts", "MV")
PRESET = os.environ.get("MV_OUTFIT_PRESET", "night").strip().lower()
OUT_DIR = os.path.join(_PRESET_DIR, "outfit_" + PRESET)
BLEND_COPY = os.path.join(_BLEND_DIR, "最初的声音_5.2_" + PRESET + ".blend")
FRAME = 958
MMD_TEX = "mmd_base_tex"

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

# (tint RGB, strength, value)。strength 是向目标色插值比例, value 是明度系数。
NEUTRAL = ((1.0, 1.0, 1.0), 0.0, 1.0)
PRESETS = {
    # 基于预览里最协调的 02_midnight, 并把白裙染色加强 (0.72)。
    "night": {
        "hair": ((0.20, 0.30, 0.82), 0.78, 0.90),
        "dress": ((0.42, 0.55, 1.00), 0.72, 1.00),
        "green": ((0.22, 0.36, 0.92), 0.75, 0.98),
        "red": ((1.00, 0.72, 0.20), 0.72, 1.05),
        "skin": ((0.88, 0.92, 1.00), 0.16, 1.00),
        "eyes": ((1.00, 0.80, 0.36), 0.45, 1.00),
    },
    "sakura": {
        "hair": ((1.00, 0.60, 0.74), 0.62, 1.00),
        "dress": ((1.00, 0.62, 0.76), 0.68, 1.00),
        "green": ((1.00, 0.64, 0.78), 0.62, 1.00),
        "red": ((1.00, 0.72, 0.74), 0.35, 1.00),
        "skin": ((1.00, 0.95, 0.97), 0.10, 1.00),
        "eyes": ((1.00, 0.90, 0.95), 0.12, 1.00),
    },
    "mint": {
        "hair": ((0.42, 0.95, 0.78), 0.58, 1.00),
        "dress": ((0.86, 1.00, 0.92), 0.36, 1.00),
        "green": ((0.34, 0.95, 0.64), 0.62, 1.00),
        "red": ((0.84, 0.54, 1.00), 0.62, 1.00),
        "skin": ((0.98, 1.00, 0.98), 0.10, 1.00),
        "eyes": ((0.82, 0.62, 1.00), 0.42, 1.00),
    },
}

LINES = []


def log(msg):
    LINES.append(str(msg))
    print("[OUTFIT] %s" % msg)


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92,
                    ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92,
                    1.055 * np.maximum(c, 0.0) ** (1.0 / 2.4) - 0.055)


def recolor(src, tint, strength, value):
    """在线性空间按 strength 插值到目标色; 保留 alpha 与纹理明暗。

    Image.pixels 实测是 byte/255 的 sRGB 数值(不做线性化), 所以先转线性
    再插值, 才能和预览里的 ShaderNodeMixRGB 观感一致。
    """
    w, h = src.size[:]
    buf = np.empty(w * h * 4, dtype=np.float32)
    src.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, 4)
    rgb = srgb_to_linear(np.clip(arr[:, :, :3], 0.0, 1.0)) * value
    t = srgb_to_linear(np.array(tint, dtype=np.float32))
    out = linear_to_srgb(rgb * (1.0 - strength) + t * strength)
    arr[:, :, :3] = np.clip(out, 0.0, 1.0)
    return w, h, arr


def write_png(name, w, h, arr, abs_path):
    img = bpy.data.images.new(name, width=w, height=h, alpha=True)
    # 不要在 foreach_set 之后改 colorspace_settings: 实测那会清空 pixel
    # buffer, 保存出的 PNG 全黑(上一版 12 张贴图 MD5 全同就是这个坑)。
    # 新建 image 的默认 sRGB 已与这些源颜色贴图一致。
    img.pixels.foreach_set(arr.ravel())
    img.update()
    img.filepath_raw = abs_path
    img.file_format = "PNG"
    img.save()
    return img


def main():
    if PRESET not in PRESETS:
        raise RuntimeError("未知 preset=%s (%s)" %
                           (PRESET, "|".join(PRESETS)))
    os.makedirs(OUT_DIR, exist_ok=True)
    params = PRESETS[PRESET]
    log("=" * 64)
    log("preset=%s  out=%s" % (PRESET, OUT_DIR))
    log("blend_copy=%s" % BLEND_COPY)
    log("source_blend=%s (只读)" % bpy.data.filepath)

    mapping = []
    for mat in bpy.data.materials:
        if not (mat.use_nodes and mat.node_tree):
            continue
        tex = mat.node_tree.nodes.get(MMD_TEX)
        if tex is None or tex.type != "TEX_IMAGE" or tex.image is None:
            continue
        src = tex.image
        tint, strength, value = params.get(
            MAT_GROUP.get(mat.name), NEUTRAL)
        if strength <= 0.0:
            log("SKIP %-22s (neutral)" % mat.name)
            continue
        try:
            w, h, arr = recolor(src, tint, strength, value)
        except Exception as e:
            log("FAIL %-22s recolor: %r" % (mat.name, e))
            continue
        fname = mat.name + ".png"
        abs_path = os.path.join(OUT_DIR, fname)
        # 换装副本落在 Assets/mv/pro/ 根，贴图在 lib/char/SourMiku/ 下；
        # Blender 的 // 以 .blend 所在目录为基准，必须带上这段前缀。
        rel_path = "//lib/char/SourMiku/outfit_%s/%s" % (PRESET, fname)
        # recolor_map.json 的 out_png 仍按 doctor 的 lib/char/SourMiku 基准书写
        map_rel_path = "//outfit_%s/%s" % (PRESET, fname)
        tmp_name = "_MV_OUTFIT_" + mat.name
        write_png(tmp_name, w, h, arr, abs_path)
        # check_existing=False: 必须拿到独立的 FILE image, 否则 load 会
        # 复用上面那个 GENERATED image, 之后一旦移除就变成悬空引用。
        # 临时 GENERATED image 无用户, 保存 .blend 时不会被写入。
        loaded = bpy.data.images.load(abs_path, check_existing=False)
        # 读回落盘结果做硬校验: 防止 GENERATED image 写出空 buffer 而
        # 静默产出全黑贴图(上一版就是这么漏掉的)。
        chk = np.empty(w * h * 4, dtype=np.float32)
        loaded.pixels.foreach_get(chk)
        mean = float(chk.reshape(h, w, 4)[:, :, :3].mean())
        if mean < 0.01:
            raise RuntimeError("改色贴图写出为空(全黑): %s mean=%.4f" %
                               (fname, mean))
        loaded.filepath = rel_path
        tex.image = loaded
        mapping.append({
            "material": mat.name,
            "group": MAT_GROUP.get(mat.name),
            "source_image": src.name,
            "source_file": src.filepath,
            "out_png": map_rel_path,
            "tint": list(tint), "strength": strength, "value": value,
            "size": [w, h],
            "mean": round(mean, 4),
        })
        log("OK   %-22s %-8s %dx%d str=%.2f mean=%.3f" %
            (mat.name, MAT_GROUP.get(mat.name), w, h, strength, mean))

    if len(mapping) < 10:
        raise RuntimeError("改色贴图覆盖太少: %d" % len(mapping))

    with open(os.path.join(OUT_DIR, "recolor_map.json"), "w",
              encoding="utf-8") as f:
        json.dump({"preset": PRESET, "params": params,
                   "materials": mapping}, f, ensure_ascii=False, indent=2)

    # 自检预览帧 (仍是同一 headless 会话, 不写源 .blend)
    scene = bpy.context.scene
    orig_pct = scene.render.resolution_percentage
    orig_fmt = scene.render.image_settings.file_format
    orig_path = scene.render.filepath
    scene.frame_set(FRAME)
    scene.render.resolution_percentage = 25
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.join(OUT_DIR, "preview")
    bpy.ops.render.render(write_still=True)
    log("preview -> %s.png" % scene.render.filepath)

    # 副本必须保留源工程的 4K 输出设置; 当前帧留在 FRAME 方便打开即验证。
    scene.render.resolution_percentage = orig_pct
    scene.render.image_settings.file_format = orig_fmt
    scene.render.filepath = orig_path
    # 重跑不生成 .blend1 备份 (本工程约定不删文件)
    try:
        bpy.context.preferences.filepaths.save_version = 0
    except Exception:
        pass
    # 另存副本: copy=True 保持当前文件仍指向源 .blend
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_COPY, copy=True)
    log("blend copy saved: %s (%.1f MB)" %
        (BLEND_COPY, os.path.getsize(BLEND_COPY) / 1048576.0))
    log("DONE materials=%d (source blend untouched)" % len(mapping))


try:
    main()
except Exception as e:
    import traceback
    log("ERROR: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    import sys
    if _SETUP not in sys.path:
        sys.path.insert(0, _SETUP)
    import mv_log
    rep = mv_log.report_path("ChuyingOutfitApply_result.txt")
    with open(rep, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print("[OUTFIT] report -> %s" % rep)
