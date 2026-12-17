# -*- coding: utf-8 -*-
"""编辑器内验收: 验证全部 SEC_* 的 Possessable 绑定真的能解析到关卡里的 Actor。

这是 possessable 事件后的正确验收标准 —— 无头结构验证不等于编辑器解析成功。
用法: 编辑器 Python 控制台 (当前关卡 MV_Stage):
    import sys; sys.path.append(r"<工程根>\Scripts\MV")
    import _debug._verify_sections_in_editor as v; v.run()
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mv_paths as P
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import unreal

try:
    from contract import light_presets as _lp
    _d = _lp.load()

    def _preset(light):
        p = _lp.resolve(_d, tone=light)
        if not p:
            return None
        key = p["lights"]["key"]
        return (float(key["temperature"]), float(key["intensity"]) / 8.0)
except Exception:
    _d = None

    def _preset(light):
        # 加载失败回退内置最小表 (与 s08_light/build.py fallback 一致)
        return {"cold": (8500.0, 1.2), "neutral": (6500.0, 1.0), "warm": (3800.0, 1.3)}.get(light)


def load_sections_json():
    import json
    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def run():
    world = unreal.EditorLevelLibrary.get_editor_world()
    stage_labels = {a.get_actor_label() for a in
                    unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)}
    d = load_sections_json()
    fps = int(d["fps"])
    ok_all = True

    for sec in d["sections"]:
        sid = sec["id"]
        seq_path = P.section_seq_game(sid)
        seq = unreal.EditorAssetLibrary.load_asset(seq_path)
        if seq is None:
            unreal.log_error("[VERIFY] %s 缺失" % seq_path)
            ok_all = False
            continue
        SEQX = unreal.MovieSceneSequenceExtensions
        bindings = list(SEQX.get_bindings(seq))
        bind_names = {b.get_name() for b in bindings}

        # 1. 每个绑定名必须能在当前关卡解析到真实 Actor (possessable 解析验证)
        unresolved = [n for n in bind_names if n not in stage_labels]

        # 2. 相机剪辑必须存在且指向已解析的相机绑定
        cam_name = sec.get("cam") or "MV_Cam_Wide"
        cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
        n_cuts = sum(len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
                     for t in cuts)
        cam_binding_ok = cam_name in bind_names and cam_name in stage_labels

        # 3. 角色绑定存在且可解析
        char_ok = "LanRuo" in bind_names and "LanRuo" in stage_labels

        # 4. 灯光序列驱动: SEC 里有 MV_KeyLight 绑定且带 FloatTrack (温度/强度关键帧)
        kl_ok = "MV_KeyLight" in bind_names
        if kl_ok:
            klb = next(b for b in bindings if b.get_name() == "MV_KeyLight")
            kl_ok = any(t.get_class().get_name() == "MovieSceneFloatTrack"
                        for t in klb.get_tracks())

        ok = (not unresolved) and n_cuts >= 1 and cam_binding_ok and char_ok and kl_ok
        ok_all = ok_all and ok
        status = "[OK]  " if ok else "[FAIL]"
        unreal.log("%s SEC_%s 绑定=%s 未解析=%s cuts=%d cam=%s char=%s light_seq=%s"
                   % (status, sid, sorted(bind_names), unresolved or "无",
                      n_cuts, cam_binding_ok, char_ok, kl_ok))

    unreal.log("[VERIFY] %s" % ("ALL PASS" if ok_all else "HAS FAILURES"))
    return ok_all
