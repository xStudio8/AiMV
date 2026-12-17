# -*- coding: utf-8 -*-
"""检查 / 修复主文件 GUI 视口状态。

真实 GUI 截图实测（主文件全部对象为 linked）：
  CAMERA + MATERIAL(源工程默认) : 纯黑 + 灰色取景框, 角色不显示 -> 「打开为空」
  MATERIAL(Material Preview)   : linked 材质不渲染, 角色消失只剩橙色轮廓
  RENDERED                     : headless(-b) 保存时被降级成 SOLID, 写不进 .blend
  SOLID + color_type=MATERIAL  : 角色可见, 但只有灰白 viewport display color
  SOLID + color_type=TEXTURE   : 角色带完整换装贴图配色, 轻量且可持久化 <- 选它

Workbench 的 TEXTURE 模式直接画贴图, 不依赖 linked 材质的预览着色器,
也不依赖 scene.camera 求值, 是这个 linked 主文件唯一既可见又有颜色的
默认视口。准确成片仍以 F12 为准 (视口不走合成器 / DOF)。

用法 (顺序: 先 check 得到失败用例, 再 fix, 再 check):
  blender.exe -b <master.blend> --python master_ui_guard.py -- --check
  blender.exe -b <master.blend> --python master_ui_guard.py -- --fix
可选基线: --expected-objects N / --expected-frame N
        （或环境变量 MV_UI_EXPECTED_OBJECTS / MV_UI_EXPECTED_FRAME）
"""
import argparse
import math
import os
import sys

import bpy
from mathutils import Euler

GOOD_ROT = Euler((math.radians(70.0), 0.0, math.radians(20.0)),
                 "XYZ").to_quaternion()
VIEW_LOC = (0.0, 0.0, 1.0)
VIEW_DIST = 8.0


def log(msg):
    print("[UI] %s" % msg)


def layout_v3d():
    out = []
    for screen in bpy.data.screens:
        if screen.name != "Layout":
            continue
        for area in screen.areas:
            if area.type == "VIEW_3D":
                out.append(area.spaces.active)
    return out


def apply_viewport(sp):
    """透视 + Workbench 贴图着色 + overlays, 确定可见且带换装配色。"""
    rv = sp.region_3d
    rv.view_perspective = "PERSP"
    rv.view_location = VIEW_LOC
    rv.view_distance = VIEW_DIST
    rv.view_rotation = GOOD_ROT
    try:
        rv.view_camera_zoom = 0.0
        rv.view_camera_offset = (0.0, 0.0)
    except Exception:
        pass
    sp.shading.type = "SOLID"
    sp.shading.color_type = "TEXTURE"
    sp.overlay.show_overlays = True
    sp.overlay.show_floor = True
    sp.overlay.show_axis_x = True
    sp.overlay.show_axis_y = True
    sp.clip_start = 0.01
    sp.clip_end = 1000.0


def checks(expected_objects=None, expected_frame=None):
    sc = bpy.context.scene
    vl = bpy.context.view_layer
    r = []

    def ck(name, ok, detail=""):
        r.append((name, bool(ok), detail))
        log("%-4s %-46s %s" % ("OK" if ok else "FAIL", name, detail))

    if expected_objects is not None:
        ck("对象总数 %d" % expected_objects,
           len(bpy.data.objects) == expected_objects,
           "data=%d" % len(bpy.data.objects))
    ck("view_layer 有对象", len(vl.objects) >= 6,
       "view_layer=%d" % len(vl.objects))
    for n in ("Body", "Face"):
        o = bpy.data.objects.get(n)
        ck("%s 视口可见" % n, o is not None and o.visible_get(),
           "visible=%s" % (o.visible_get() if o else "MISSING"))
    ck("scene.camera 有效", sc.camera is not None,
       sc.camera.name if sc.camera else "None")
    if expected_frame is not None:
        ck("当前帧 %d" % expected_frame,
           sc.frame_current == expected_frame,
           "frame=%d" % sc.frame_current)

    spaces = layout_v3d()
    ck("Layout 有 3D 视口", len(spaces) > 0, "n=%d" % len(spaces))
    for i, sp in enumerate(spaces):
        rv = sp.region_3d
        ck("Layout 视口[%d] 为透视视图" % i,
           rv.view_perspective == "PERSP",
           "persp=%s" % rv.view_perspective)
        ck("Layout 视口[%d] 为 SOLID 着色" % i,
           sp.shading.type == "SOLID",
           "shading=%s" % sp.shading.type)
        ck("Layout 视口[%d] 显示贴图(TEXTURE)" % i,
           sp.shading.color_type == "TEXTURE",
           "color_type=%s" % sp.shading.color_type)
        ck("Layout 视口[%d] overlays 开启" % i,
           bool(sp.overlay.show_overlays),
           "overlays=%s" % sp.overlay.show_overlays)
        ck("Layout 视口[%d] 距离合理" % i,
           2.0 <= rv.view_distance <= 20.0,
           "dist=%.2f" % rv.view_distance)

    missing = [os.path.basename(lib.filepath)
               for lib in bpy.data.libraries
               if not os.path.isfile(bpy.path.abspath(lib.filepath))]
    ck("链接库全部可解析", not missing, "missing=%s" % missing)

    ng = getattr(sc, "compositing_node_group", None)
    rl = [n for n in ng.nodes if n.type == "R_LAYERS"] if ng else []
    sc_ptr = sc.as_pointer()
    ck("合成器 Render Layers 指向主场景",
       bool(rl) and all(n.scene is not None
                        and n.scene.as_pointer() == sc_ptr for n in rl),
       "ng=%s linked=%s rl=%s" %
       (ng.name if ng else None, bool(ng.library) if ng else None,
        [(n.scene.name if n.scene else None,
          len(n.scene.objects) if n.scene else 0,
          n.scene.camera.name if n.scene and n.scene.camera else None)
         for n in rl]))
    return r


def fix():
    path = bpy.data.filepath
    try:
        win = bpy.context.window
        if win and "Layout" in bpy.data.workspaces:
            win.workspace = bpy.data.workspaces["Layout"]
            log("active workspace -> Layout")
    except Exception as e:
        log("WARN workspace: %r" % e)
    for i, sp in enumerate(layout_v3d()):
        old = (sp.region_3d.view_perspective, sp.shading.type,
               sp.shading.color_type)
        apply_viewport(sp)
        log("fix Layout v3d[%d]: %s -> PERSP/SOLID/TEXTURE "
            "loc=%s dist=%.1f" % (i, old, VIEW_LOC, VIEW_DIST))
    try:
        bpy.context.preferences.filepaths.save_version = 0
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    log("saved %s (%.2f MB)" % (path, os.path.getsize(path) / 1048576.0))


def _parse_args(argv=None):
    if argv is None:
        argv = list(sys.argv)
        argv = argv[argv.index("--") + 1:] if "--" in argv else []
    else:
        argv = list(argv)
        if "--" in argv:
            argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description="s05 主文件 UI 视口守卫")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="只检查（默认）")
    g.add_argument("--fix", action="store_true", help="修复后复检")
    ap.add_argument("--expected-objects", type=int, default=None,
                    help="对象总数基线（默认不比较）")
    ap.add_argument("--expected-frame", type=int, default=None,
                    help="当前帧基线（默认不比较）")
    return ap.parse_args(argv)


def _int_env(name):
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return None
    return int(raw)


def main(argv=None):
    args = _parse_args(argv)
    try:
        expected_objects = (args.expected_objects
                            if args.expected_objects is not None
                            else _int_env("MV_UI_EXPECTED_OBJECTS"))
        expected_frame = (args.expected_frame
                          if args.expected_frame is not None
                          else _int_env("MV_UI_EXPECTED_FRAME"))
    except ValueError as e:
        log("FAIL invalid expected baseline: %s" % e)
        return 2
    mode = "fix" if args.fix else "check"
    log("mode=%s file=%s" % (mode, bpy.data.filepath))
    r = checks(expected_objects, expected_frame)
    failed = [n for n, ok, _ in r if not ok]
    log("RESULT=%s total=%d failed=%d %s" %
        ("PASS" if not failed else "FAIL", len(r), len(failed), failed))
    if mode == "check":
        return 0 if not failed else 1
    try:
        fix()
    except Exception as e:
        log("FAIL fix: %r" % e)
        return 1
    r = checks(expected_objects, expected_frame)
    failed = [n for n, ok, _ in r if not ok]
    log("RESULT_AFTER_FIX=%s total=%d failed=%d %s" %
        ("PASS" if not failed else "FAIL", len(r), len(failed), failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
