# -*- coding: utf-8 -*-
"""探针 v5: BoneNode 字段 introspect + 逐帧采样"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance5_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ANIM = "/Game/MV/Motions/侠客行/侠客行-all"
anim = unreal.EditorAssetLibrary.load_asset(ANIM)
if not anim:
    p("NOT FOUND")
else:
    skel = anim.get_editor_property("skeleton")
    tree = skel.get_editor_property("bone_tree")
    p("bone_tree len=%d" % len(tree))
    node = tree[0]
    props = []
    try:
        props = node.properties()
    except Exception:
        pass
    p("BoneNode properties(): %s" % props)
    for attr in ("name", "bone_name", "fname", "node_name"):
        try:
            p("  node.%s = %r" % (attr, getattr(node, attr)))
        except Exception as e:
            p("  node.%s err" % attr)
    # 直接属性访问
    try:
        names = [n.name for n in tree]
        p("通过 .name 枚举成功: %d 个" % len(names))
        p("前 60: %s" % names[:60])
    except Exception as e:
        p(".name 枚举失败: %s" % e)
        try:
            names = [n.get_editor_property("name") for n in tree]
            p("通过 get_editor_property 枚举成功: %d 个" % len(names))
            p("前 60: %s" % names[:60])
        except Exception as e2:
            p("get_editor_property 失败: %s" % e2)
            names = None
    # 逐帧采样(单帧签名)
    for b in ["センター", "左足", "上半身", "J_Bip_C_Hips", "LeftFoot"]:
        try:
            t = unreal.AnimationLibrary.get_bone_pose_for_frame(anim, b, 3600, False)
            loc = t.translation
            p("  %s @f3600 pos=(%.2f,%.2f,%.2f)" % (b, loc.x, loc.y, loc.z))
        except Exception as e:
            p("  %s ERR: %s" % (b, str(e)[:120]))
flush()
print("[ProbeDance5] done")
