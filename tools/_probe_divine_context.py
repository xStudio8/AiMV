# -*- coding: utf-8 -*-
"""只读探针：命令行(-b)下能否给 Divine Cut 伪造 VIEW_3D context。"""
import bpy


_L = []


def p(tag, msg):
    print("[CTX] %-18s %s" % (tag, msg))
    _L.append("%s: %s" % (tag, msg))


p("background", str(bpy.app.background))
p("windows", str(len(bpy.context.window_manager.windows)))
p("screens", str([s.name for s in bpy.data.screens]))

v3d = None
region = None
cur_screen = bpy.context.window.screen if bpy.context.window else None
p("current_screen", str(cur_screen.name if cur_screen else None))
if cur_screen:
    p("cur_areas", str([a.type for a in cur_screen.areas]))

# temp_override 要求 area 必须属于当前 window.screen，不能随便从别的 screen 拿
candidates = ([cur_screen] if cur_screen else []) + list(bpy.data.screens)
for scr in candidates:
    hit = next((a for a in scr.areas if a.type == 'VIEW_3D'), None)
    if hit is None:
        continue
    reg = next((r for r in hit.regions if r.type == 'WINDOW'), None)
    if reg is None:
        continue
    if cur_screen and scr != cur_screen:
        try:
            bpy.context.window.screen = scr
            cur_screen = bpy.context.window.screen
            p("screen_switched", str(cur_screen.name))
        except Exception as e:
            p("screen_switch.err", repr(e))
            continue
    if scr == cur_screen:
        v3d, region = hit, reg
        p("screen", scr.name)
        break

p("v3d_area", str(v3d.type if v3d else None))
p("window_region", str(region.type if region else None))

import sys
import traceback


def flush():
    sys.stdout.flush()
    sys.stderr.flush()


if v3d is not None and region is not None:
    try:
        p("window", str(bpy.context.window))
        with bpy.context.temp_override(window=bpy.context.window,
                                       area=v3d, region=region):
            p("ctx.area", str(bpy.context.area.type if bpy.context.area else None))
            flush()
            p("ctx.space_data", str(
                bpy.context.space_data.type if bpy.context.space_data else None))
            p("ui_type", str(getattr(bpy.context.area, "ui_type", None)))
            flush()
            try:
                p("view_axis.poll", str(bpy.ops.view3d.view_axis.poll()))
                p("view_axis.call", str(bpy.ops.view3d.view_axis(type='FRONT')))
            except Exception:
                p("view_axis.err", traceback.format_exc().replace("\n", " | "))
            try:
                p("snap_cursor.poll",
                  str(bpy.ops.view3d.snap_cursor_to_selected.poll()))
            except Exception:
                p("snap_cursor.err", traceback.format_exc().replace("\n", " | "))
            try:
                p("shading", str(bpy.context.space_data.shading.type))
            except Exception:
                p("shading.err", traceback.format_exc().replace("\n", " | "))
    except Exception:
        p("override.err", traceback.format_exc().replace("\n", " | "))
else:
    p("verdict", "FAIL - 无 VIEW_3D area/WINDOW region，必须起 GUI 模式")

p("done", "probe finished")
flush()
try:
    import mv_log
    mv_log.write_text("probe_divine_context_result.txt", _L, stage="s02_model")
except Exception:
    pass
