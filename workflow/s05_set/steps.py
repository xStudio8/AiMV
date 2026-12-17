# -*- coding: utf-8 -*-
"""s05 场景资产: D1 舞台场景。"""
import unreal

from workflow._runner.core import step
from workflow._runner.ue_helpers import (
    _Holder, _char_comps, _load_level, _mesh_for_skeleton,
    _run_chuying_import, _seq_anim_skeleton)
from ue.report import VERDICT_PASS, VERDICT_FAIL


@step("D1", "舞台场景", "相机/灯光/角色 Actor 是否就位", scene="chuying")
def d1_stage(c):
    c = _Holder()
    def inspect(c):
        _load_level(c)
        world = unreal.EditorLevelLibrary.get_editor_world()
        cams, lights, chars = [], [], []
        for actor in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
            cls = actor.get_class().get_name()
            loc = actor.get_actor_location()
            rec = {"name": actor.get_name(), "class": cls,
                   "loc": [round(loc.x, 1), round(loc.y, 1), round(loc.z, 1)]}
            if "Camera" in cls:
                cams.append(rec)
            elif "Light" in cls:
                lights.append(rec)
            elif "SkeletalMesh" in cls:
                chars.append(rec)
        return VERDICT_PASS, {"cameras": cams, "lights": lights,
                               "characters": chars}

    def validate(c):
        data = inspect(c)[1]
        return (VERDICT_PASS if data["cameras"] and data["lights"]
                else VERDICT_FAIL), data

    def correct(c):
        """校正: 让关卡角色 Actor 的网格与序列动画的骨架一致。

        场景侧一致性 (序列侧由 C2 correct 负责); 换绑后仍需 D3 correct
        重标定相机 (网格换了, 角色位置可能变)。
        """
        seq_path = c["args"].get("seq",
                                  "/Game/MV/Sequences/最初的声音/MV_Master_Chuying")
        seq = unreal.load_asset(seq_path)
        skel = _seq_anim_skeleton(seq) if seq else None
        if skel is None:
            return VERDICT_FAIL, {"error": "序列里没有可用动画, 无法判定目标骨架"}
        cand = _mesh_for_skeleton(skel)
        if cand is None:
            return VERDICT_FAIL, {"error": "工程里没有绑定该骨架的网格"}
        changed, ok_names = [], []
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh = comp.get_editor_property("skeletal_mesh")
                cur = mesh.get_editor_property("skeleton") if mesh else None
            except Exception:
                continue
            if cur == skel:
                ok_names.append(name)
                continue
            try:
                comp.set_editor_property("skeletal_mesh", cand)
                changed.append("%s -> %s" % (name, cand.get_path_name()))
            except Exception as e:
                changed.append("%s ERR %s" % (name, repr(e)[:70]))
        if changed:
            try:
                unreal.EditorLevelLibrary.save_current_level()
            except Exception:
                pass
        return (VERDICT_FAIL if any("ERR" in x for x in changed) else VERDICT_PASS), {
            "rebound": changed, "already_ok": ok_names,
            "target_skeleton": skel.get_path_name(),
            "note": "换网格后需补跑 D3 correct 重标定相机"}

    def fix(c):
        """修复: 同进程跑 import_chuying_mv.py (它 import 即执行, 重建场景)。"""
        return _run_chuying_import(c)

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c
