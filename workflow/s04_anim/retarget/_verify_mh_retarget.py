# -*- coding: utf-8 -*-
"""模块说明: 抽查 Retargeted_GASP_To_MetaHuman_M/_F 产物是否为非静止动画。

统计每支持产的骨骼轨道帧间变化数, 输出 moving>0 为有效。
"""
import unreal

al = unreal.AnimationLibrary
ROOTS = [
    "/Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_M",
    "/Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_F",
]


def check(path):
    a = unreal.load_asset(path)
    if not a:
        return "missing"
    names = list(al.get_animation_track_names(a))
    if not names:
        return "no_tracks"
    moving = 0
    for n in names:
        vals = []
        for t in (0.0, 0.7, 1.4, 2.1):
            try:
                tr = al.get_bone_pose_for_time(a, n, t, False)
                r = tr.get_editor_property("rotation")
                v = tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) == 4 and max(
                max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:]) > 0.001:
            moving += 1
    return "tracks=%d moving=%d %s" % (len(names), moving,
                                       "OK" if moving > 0 else "FAIL")


bad = 0
import io
import os
_lines = []
# commandlet 下资产注册表不会自动扫新目录, 必须手动同步扫描 (见 AGENTS.md 经验)
unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(ROOTS, False)
for root in ROOTS:
    for f in sorted(unreal.EditorAssetLibrary.list_assets(root, False, False)):
        r = check(f)
        if "OK" not in r:
            bad += 1
        _lines.append("[MH-VERIFY] %s -> %s" % (f.rsplit("/", 1)[-1], r))
_lines.append("[MH-VERIFY] RESULT bad=%d" % bad)
_out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_verify_mh_retarget.out")
io.open(_out, "w", encoding="utf-8").write("\n".join(_lines))
