# -*- coding: utf-8 -*-
"""只读诊断: 列出 FBX 骨架全骨名 + 验证左右骨名翻译后的 6 条链能否建立。

注意: 不调用 save_asset, 对 IKRig 的改动只在内存里。
"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import unreal

from mv_log import write_report

AL = unreal.AnimationLibrary
L = []


def p(s):
    L.append(str(s))


def to_fbx(name):
    """标准骨架 '左肩'/'右足首' -> Blender FBX 骨架 '肩_l'/'足首_r'。"""
    if name.startswith("左"):
        return name[1:] + "_l"
    if name.startswith("右"):
        return name[1:] + "_r"
    return name


anim = unreal.load_asset(
    "/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F")
names = [str(x) for x in AL.get_animation_track_names(anim)]
p("FBX anim tracks=%d" % len(names))
p("ALL NAMES:")
for i in range(0, len(names), 8):
    p("  %4d: %s" % (i, " | ".join(names[i:i + 8])))

for b in ("肩_l", "肩c_l", "腕_l", "ひじ_l", "手首_l",
          "肩_r", "肩c_r", "腕_r", "ひじ_r", "手首_r",
          "足_l", "ひざ_l", "足首_l", "足_r", "ひざ_r", "足首_r",
          "センター", "上半身", "首", "頭"):
    p("  has %-10s = %s" % (b, b in names))

p("=" * 60)
src = unreal.load_asset("/Game/Characters/Rig/MMD/IKR_MMD_Standard")
src_ctl = unreal.IKRigController.get_controller(src)
chains = []
for c in src_ctl.get_retarget_chains():
    n = str(c.get_editor_property("chain_name"))
    chains.append((n,
                   str(src_ctl.get_retarget_chain_start_bone(n)),
                   str(src_ctl.get_retarget_chain_end_bone(n))))
p("source chains=%s" % chains)

rig = unreal.load_asset("/Game/Characters/Rig/MMD/IKR_FBX_lanruo_Apose")
ctl = unreal.IKRigController.get_controller(rig)
p("rig mesh=%s" % (ctl.get_skeletal_mesh().get_path_name()
                   if ctl.get_skeletal_mesh() else "None"))
for c in list(ctl.get_retarget_chains()):
    ctl.remove_retarget_chain(str(c.get_editor_property("chain_name")))
p("cleared -> %d" % len(ctl.get_retarget_chains()))

for n, s, e in chains:
    ts, te = to_fbx(s), to_fbx(e)
    try:
        r = ctl.add_retarget_chain(n, ts, te, n + "_goal")
        p("add %-9s %s -> %s  ret=%r count=%d" %
          (n, ts, te, r, len(ctl.get_retarget_chains())))
    except Exception as ex:
        p("add %-9s EXC %r" % (n, ex))
p("final chains=%s" % [
    (str(c.get_editor_property("chain_name")),
     str(ctl.get_retarget_chain_start_bone(str(c.get_editor_property("chain_name")))),
     str(ctl.get_retarget_chain_end_bone(str(c.get_editor_property("chain_name")))))
    for c in ctl.get_retarget_chains()])

p("=" * 60)
rtg = unreal.load_asset("/Game/Characters/Rig/MMD/RTG_Standard_To_FBX_lanruo_Apose")
rc = unreal.IKRetargeterController.get_controller(rtg)
for m in ("set_source_chain", "get_source_chain", "auto_map_chains",
          "get_all_chain_settings", "get_ik_rig"):
    f = getattr(rc, m, None)
    p("%s doc=%s" % (m, (f.__doc__ or "")[:400]))
for n, _, _ in chains:
    try:
        p("  get_source_chain(%s) = %r" % (n, rc.get_source_chain(n)))
    except Exception as ex:
        p("  get_source_chain(%s) EXC %r" % (n, ex))
try:
    rc.auto_map_chains()
    p("auto_map_chains OK")
    for n, _, _ in chains:
        p("  after auto: %s -> %r" % (n, rc.get_source_chain(n)))
except Exception as ex:
    p("auto_map_chains EXC %r" % ex)

p("NOTE: 诊断用, 未保存")
write_report("_fbx_chain_fix_probe_result.txt", "\n".join(L))
