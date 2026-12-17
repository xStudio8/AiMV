# -*- coding: utf-8 -*-
"""Divine Cut 换装状态诊断（只读）。

回答一个问题：点完按钮后「没有报错但没换装」，究竟卡在哪一步？

Divine Cut 的生成链是 4 个不同的 operator，Bind 不生成任何网格：
  STEP1  New Cloth            -> object.build_rig      (建 Cloth Rig Factory)
  STEP2  Generate * Rig       -> object.generate_rig_*  (摆测量圆环，删 Factory)
  STEP3  Generate *           -> object.generate_*      (真正产出 Divine_* 网格)
  STEP4  Bind / Cache to Bake (只绑已有网格，不新建)

两种运行方式：
  1) 命令行（读磁盘上的文件）:
     blender -b <trial.blend> --python diagnose_divine_cut_state.py
  2) GUI 内（读当前内存状态，才能看到未保存的操作）:
     Scripting -> Text Editor -> Open 本文件 -> Run Script，看 System Console

只读：不修改对象、不调用任何 operator、不保存 .blend、不删除文件。
报告: Saved/MV/Log/<YYYYMMDD>/DivineCutState_<stamp>.json
"""
import json
import os
import time

import bpy

FACTORY = "Cloth Rig Factory"
CIRCLE_HINTS = (
    "BiceptCircle", "KneeCircle", "WaistLower", "WaistCircle",
    "NeckCircle", "ShoulderCircle", "AnkleCircle", "ThighCircle",
    "NipplePoint", "GroinPoint",
)
LOOP_KEY = "bl_ext.blender_org.looptools"
MODKEY = "bl_ext.blender_org.modifier_tools"

TOP_TYPES = {
    "TOP", "CLOSEDSHIRT", "OPENSHIRT", "BLAZER", "PUFFERJACKET",
    "VARSITYJACKET", "KIMONO", "CAMISOLE",
}
RIG_BTN = {
    "TROUSERS": ("Generate Trouser Rig", "Generate Trouser"),
    "SKIRT": ("Generate Skirt Rig", "Generate Skirt"),
    "JUMPSUIT": ("Generate Jumpsuit Rig", "Generate Jumpsuit"),
}

REPORT = {}
LINES = []


def out(tag, msg):
    line = "[DC] %-7s %s" % (tag, msg)
    LINES.append(line)
    print(line)


def scene_name(ptr):
    return ptr.name if ptr is not None else "None"


def log_dir():
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ""
    if here and os.path.isdir(here):
        mv_root = os.path.dirname(os.path.dirname(here))
        if mv_root not in sys.path:
            sys.path.insert(0, mv_root)
        import mv_log
        return mv_log.log_dir(stage="qa")
    return None


def check_addons():
    addons = set(bpy.context.preferences.addons.keys())
    dc = "DivineCut" in addons
    loop = LOOP_KEY in addons
    mod = MODKEY in addons
    bridge = hasattr(bpy.ops.mesh, "looptools_bridge")
    gate = bpy.context.preferences.addons.get(LOOP_KEY) is not None
    out("ADDON", "DivineCut=%s LoopTools=%s ModifierTools=%s(可选)" %
        (dc, loop, mod))
    out("ADDON", "mesh.looptools_bridge=%s  build_rig 前置检查可放行=%s" %
        (bridge, gate))
    if not loop or not gate:
        out("BLOCK", "LoopTools 未启用 -> New Cloth(build_rig) 会直接 "
            "return FINISHED，只在状态栏报 ERROR，按钮看着「点了没反应」")
        out("BLOCK", "修复: blender -b --python-expr "
            "\"import bpy; bpy.ops.extensions.package_install(repo_index=0, "
            "pkg_id='looptools', enable_on_install=True); "
            "bpy.ops.wm.save_userpref()\" 然后重启 GUI")
    REPORT["addons"] = {"divinecut": dc, "looptools": loop,
                        "modifier_tools": mod, "bridge_op": bridge,
                        "build_rig_gate": gate}
    return loop and gate


def check_context():
    sc = bpy.context.scene
    ctype = getattr(sc, "cloth_type", "?")
    active = bpy.context.view_layer.objects.active
    sel = [o.name for o in bpy.context.selected_objects]
    out("CTX", "mode=%s  active=%s (%s)  selected=%s" %
        (bpy.context.mode, scene_name(active),
         active.type if active else "-", sel[:8]))
    out("CTX", "cloth_type=%s  character_object=%s  cloth_object=%s  "
        "armature_object=%s" %
        (ctype, scene_name(getattr(sc, "character_object", None)),
         scene_name(getattr(sc, "cloth_object", None)),
         scene_name(getattr(sc, "armature_object", None))))
    if active is not None and active.type != "MESH":
        out("BLOCK", "active 不是 MESH -> build_rig 会报 "
            "'Selected object is not a Mesh' 后静默返回；请选中角色网格 Body")
    if getattr(sc, "character_object", None) is None:
        out("HINT", "character_object 为空；build_rig 会用 active 自动填，"
            "也可手动: bpy.context.scene.character_object = bpy.data.objects['Body']")
    REPORT["context"] = {
        "mode": bpy.context.mode, "active": scene_name(active),
        "active_type": active.type if active else None, "selected": sel,
        "cloth_type": ctype,
        "character_object": scene_name(getattr(sc, "character_object", None)),
        "cloth_object": scene_name(getattr(sc, "cloth_object", None)),
        "armature_object": scene_name(getattr(sc, "armature_object", None)),
    }
    return ctype


def check_stage(ctype):
    names = [o.name for o in bpy.data.objects]
    has_factory = [n for n in names if FACTORY in n]
    circles = sorted(n for n in names if any(c in n for c in CIRCLE_HINTS))
    divine = sorted(o.name for o in bpy.data.objects
                    if "Divine" in o.name and o.type == "MESH")
    out("RIG", "Cloth Rig Factory=%s  测量圆环=%d %s" %
        (bool(has_factory), len(circles), circles[:8]))
    out("CLOTH", "Divine_* 网格=%d %s" % (len(divine), divine[:10]))

    rig_btn, gen_btn = RIG_BTN.get(ctype,
                                  ("Generate Top Rig", "Generate Top"))
    if ctype in TOP_TYPES:
        rig_btn, gen_btn = "Generate Top Rig", "Generate Top"

    if divine:
        stage, nxt = "S3", "已生成网格 -> 点 Bind，再 Cache to Bake / 移除 Cloth"
        bound = []
        for n in divine:
            mods = [m.type for m in bpy.data.objects[n].modifiers]
            bound.append((n, [m for m in mods
                              if m in ("ARMATURE", "SURFACE_DEFORM")]))
        out("BIND", "各网格绑定修改器 = %s" % bound[:10])
        REPORT["bind_mods"] = bound
    elif has_factory:
        stage, nxt = "S1", ("Factory 还在 -> 先用鼠标在角色身上点满测量点，"
                            "再点 [%s]" % rig_btn)
    elif circles:
        stage, nxt = "S2", "测量圆环已就位 -> 点 [%s] 才会真正生成网格" % gen_btn
    else:
        stage, nxt = "S0", ("场景里没有任何 Divine 几何 -> 先点 [New Cloth] "
                            "(build_rig)，Bind 按钮不会凭空造衣服")

    out("STEP", "stage=%s" % stage)
    out("NEXT", nxt)
    REPORT["stage"] = {"code": stage, "next": nxt,
                       "factory": has_factory, "circles": circles,
                       "divine_meshes": divine,
                       "rig_button": rig_btn, "generate_button": gen_btn}
    return stage


def check_save():
    fp = bpy.data.filepath
    bg = bool(bpy.app.background)
    dirty = bool(getattr(bpy.data, "is_dirty", False))
    mtime = (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))
             if fp and os.path.isfile(fp) else None)
    out("SAVE", "file=%s" % (fp or "UNSAVED"))
    if bg:
        # 命令行启动时插件的 load_handler / frame_change_post 会把数据标脏,
        # 这个 is_dirty 不代表「用户有未保存改动」, 不能拿来判定。
        out("SAVE", "file_mtime=%s  objects=%d  (命令行读磁盘, is_dirty 不适用)" %
            (mtime, len(bpy.data.objects)))
        out("NOTE", "当前是命令行读取磁盘文件：若此处 Divine_* 网格为 0，"
            "说明 GUI 里的改动从未保存，或根本没生成")
    else:
        out("SAVE", "is_dirty=%s  file_mtime=%s  objects=%d" %
            (dirty, mtime, len(bpy.data.objects)))
        if dirty:
            out("BLOCK", "当前 GUI 有未保存改动 -> 关闭/重启 Blender 会全部丢失；"
                "先 Ctrl+S 保存到 role_divine_trial.blend")
        else:
            out("SAVE", "当前没有未保存改动")
    REPORT["save"] = {"file": fp, "is_dirty": dirty if not bg else None,
                      "is_dirty_applicable": not bg, "file_mtime": mtime,
                      "objects": len(bpy.data.objects), "background": bg}


def main():
    out("MODE", "%s  blender=%s" %
        ("HEADLESS(读磁盘)" if bpy.app.background else "GUI(读内存)",
         bpy.app.version_string))
    ok = check_addons()
    ctype = check_context()
    stage = check_stage(ctype)
    check_save()
    out("RESULT", "deps_ok=%s stage=%s  %s" %
        (ok, stage,
         "依赖已就绪，可按 NEXT 继续" if ok else "先修复 LoopTools 并重启 GUI"))

    REPORT["generated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    REPORT["lines"] = LINES
    d = log_dir()
    if d:
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, "DivineCutState_%s.json" %
                             time.strftime("%H%M%S"))
            with open(p, "w", encoding="utf-8") as f:
                json.dump(REPORT, f, ensure_ascii=False, indent=2)
            out("REPORT", p)
        except Exception as e:
            out("REPORT", "写入失败(不影响诊断): %s" % e)
    out("NOTE", "本脚本只读，未修改或保存任何 .blend")


main()
