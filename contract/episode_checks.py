# -*- coding: utf-8 -*-
"""contract/episode_checks.py — episode.json 契约校验（单一事实源）。

模块功能：episode 契约的全部结构/语义校验规则，唯一实现。
消费方：workflow/s01_preprod/episode_contract.py（离线门禁）与 ue/build_from_json.py
（UE 层启动校验）共用本函数，禁止各自复写规则。
本模块是纯数据层：不 import unreal、不 import bpy、不启动任何进程。
"""
import re

EPISODE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
SHOT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
INTERACTION_TYPES = ("anim_notify", "spawn_actor", "trigger_event", "physics_impulse")

# 各 type 的必填字段（语义规则唯一出处）
TYPE_REQUIRED = {
    "anim_notify": ("event",),
    "spawn_actor": ("asset",),
    "trigger_event": ("target", "action"),
    "physics_impulse": ("target", "impulse"),
}


def _err_path(shot_id, field):
    return "shot %s: %s" % (shot_id or "<无 shot_id>", field)


def validate_episode(ep, content_root=None):
    """校验 episode 契约，返回 (errors, warnings)。

    errors 非空即 FAIL（遇错即 fail，UE 不自行纠错）；
    warnings 非空不阻断但必须列出（root_motion 双写等位移叠加风险）。

    content_root：可选 Content/ 根目录；提供时对 /Game 路径做离线存在性
    检查（/Game/X/Y → <content_root>/X/Y.uasset 或目录）。缺省跳过该检查。
    """
    errors = []
    warnings = []
    if not isinstance(ep, dict):
        return (["契约根必须是 JSON 对象"], [])
    for key in ("episode_id", "fps", "resolution", "shots"):
        if key not in ep:
            errors.append("契约缺字段: %s" % key)
    if errors:
        return (errors, warnings)

    ep_id = ep["episode_id"]
    if not EPISODE_ID_PATTERN.match(str(ep_id)):
        errors.append("episode_id 非法（须 [A-Za-z0-9_-]+）: %s" % ep_id)
    if not isinstance(ep["fps"], int) or ep["fps"] < 1:
        errors.append("fps 须为正整数: %r" % (ep["fps"],))
    res = ep["resolution"]
    if (not isinstance(res, list) or len(res) != 2
            or not all(isinstance(v, int) and v > 0 for v in res)):
        errors.append("resolution 须为 [宽, 高] 两个正整数: %r" % (res,))

    shots = ep["shots"]
    if not isinstance(shots, list) or not shots:
        errors.append("shots 须为非空数组")
        return (errors, warnings)

    seen = set()
    valid_spans = []
    for shot in shots:
        shot_errors = _check_shot(shot, seen, warnings, content_root)
        errors.extend(shot_errors)
        cs, ce = shot.get("cut_start"), shot.get("cut_end")
        if (not shot_errors and isinstance(cs, int) and isinstance(ce, int)
                and cs < ce):
            valid_spans.append((cs, ce, shot.get("shot_id")))
    errors.extend(_check_cut_coverage(valid_spans))
    return (errors, warnings)


def _check_cut_coverage(spans):
    """切镜覆盖检查（对齐 cutscene_agent Phase 6「active camera coverage」）：
    时间线必须连续——相邻镜头无空洞、无重叠。"""
    errors = []
    ordered = sorted(spans)
    for prev, nxt in zip(ordered, ordered[1:]):
        if nxt[0] < prev[1]:
            errors.append("切镜重叠: %s[%d,%d) 与 %s[%d,%d)"
                          % (prev[2], prev[0], prev[1], nxt[2], nxt[0], nxt[1]))
        elif nxt[0] > prev[1]:
            errors.append("切镜空洞: [%d, %d) 无镜头覆盖（%s -> %s）"
                          % (prev[1], nxt[0], prev[2], nxt[2]))
    return errors


def _check_shot(shot, seen, warnings, content_root):
    """单个 shot 的校验；errors 返回，warnings 原地追加（跨 shot 汇总）。"""
    errors = []
    sid = shot.get("shot_id")
    if not sid:
        return ["shot 缺 shot_id: %r" % (shot,)]
    if sid in seen:
        errors.append("shot_id 重复: %s" % sid)
    seen.add(sid)
    if not SHOT_ID_PATTERN.match(str(sid)):
        errors.append(_err_path(sid, "shot_id 非法（须 [A-Za-z0-9_-]+）"))

    for key in ("camera", "cut_start", "cut_end"):
        if key not in shot:
            errors.append(_err_path(sid, "缺字段: %s" % key))
    if errors:
        return errors

    cs, ce = shot["cut_start"], shot["cut_end"]
    if not isinstance(cs, int) or not isinstance(ce, int) or cs < 0 or ce <= cs:
        errors.append(_err_path(sid, "cut 区间非法（须 0 <= cut_start < cut_end）: %r..%r" % (cs, ce)))
        return errors

    cam = shot["camera"]
    for key in ("fov", "loc", "rot"):
        if key not in cam:
            errors.append(_err_path(sid, "camera 缺字段: %s" % key))
    if "loc" in cam and (not isinstance(cam["loc"], list) or len(cam["loc"]) != 3):
        errors.append(_err_path(sid, "camera.loc 须为 3 元数组"))
    if "rot" in cam and (not isinstance(cam["rot"], list) or len(cam["rot"]) != 3):
        errors.append(_err_path(sid, "camera.rot 须为 3 元数组"))

    actor = shot.get("actor") or {}
    root_motion = actor.get("root_motion", False)
    tkeys = actor.get("transform_keys") or []
    if root_motion and tkeys:
        warnings.append(_err_path(
            sid, "root_motion=true 且 transform_keys 非空：位移二选一，"
                 "UE 解释器将跳过变换轨（防位移翻倍）"))
    last_frame = None
    for i, k in enumerate(tkeys):
        if not isinstance(k, dict) or "frame" not in k or "loc" not in k or "rot" not in k:
            errors.append(_err_path(sid, "transform_keys[%d] 缺 frame/loc/rot" % i))
            continue
        f = k["frame"]
        if not isinstance(f, int) or f < 0:
            errors.append(_err_path(sid, "transform_keys[%d].frame 非法: %r" % (i, f)))
        elif not (cs <= f < ce):
            errors.append(_err_path(sid, "transform_keys[%d].frame=%s 越界 [%s, %s)" % (i, f, cs, ce)))
        if last_frame is not None and f <= last_frame:
            errors.append(_err_path(sid, "transform_keys frame 须升序: %d 后跟 %d" % (last_frame, f)))
        last_frame = f
        if not (isinstance(k["loc"], list) and len(k["loc"]) == 3):
            errors.append(_err_path(sid, "transform_keys[%d].loc 须为 3 元数组" % i))
        if not (isinstance(k["rot"], list) and len(k["rot"]) == 3):
            errors.append(_err_path(sid, "transform_keys[%d].rot 须为 3 元数组" % i))

    for i, it in enumerate(shot.get("interactions") or []):
        errors.extend(_check_interaction(sid, i, it, cs, ce, content_root))
    return errors


def _check_interaction(sid, idx, it, cs, ce, content_root):
    errors = []
    where = "interactions[%d]" % idx
    if not isinstance(it, dict):
        return [_err_path(sid, "%s 须为对象" % where)]
    f, typ = it.get("frame"), it.get("type")
    if not isinstance(f, int) or f < 0:
        errors.append(_err_path(sid, "%s.frame 非法: %r" % (where, f)))
    elif not (cs <= f < ce):
        errors.append(_err_path(sid, "%s.frame=%s 越界 [%s, %s)" % (where, f, cs, ce)))
    if typ not in INTERACTION_TYPES:
        errors.append(_err_path(sid, "%s.type 非法: %r（须 ∈ %s）" % (where, typ, INTERACTION_TYPES)))
        return errors
    for key in TYPE_REQUIRED[typ]:
        if not it.get(key):
            errors.append(_err_path(sid, "%s（type=%s）缺必填字段: %s" % (where, typ, key)))
    if typ == "spawn_actor" and content_root and it.get("asset"):
        errors.extend(_check_game_asset(sid, "%s.asset" % where, it["asset"], content_root))
    return errors


def _check_game_asset(sid, field, game_path, content_root):
    """/Game/X/Y → <content_root>/X/Y(.uasset) 离线存在性检查（尽力而为）。"""
    if not game_path.startswith("/Game/"):
        return [_err_path(sid, "%s 非 /Game 路径: %s" % (field, game_path))]
    rel = game_path[len("/Game/"):]
    stem = os_path_join(content_root, rel)
    for cand in (stem + ".uasset", stem):
        if os_path_exists(cand):
            return []
    return [_err_path(sid, "%s 资产在 Content/ 下不存在: %s（content_root=%s）"
                      % (field, game_path, content_root))]


# 文件系统小助手：便于测试注入（保持本模块 IO 面最小）
def os_path_exists(p):
    import os
    return os.path.exists(p)


def os_path_join(*parts):
    import os
    return os.path.join(*parts)
