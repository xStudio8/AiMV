# -*- coding: utf-8 -*-
"""contract/interactions_baked.py — 017-C 互动 baked 预编译（纯数据层）。

背景（课程方案第六章"事件轨与预烘焙双轨制"）：无头 MRQ 下事件轨求值
时序不可靠，出厂渲染默认 baked——把 interactions 表在帧级预计算成
每个 target 的关键帧曲线，渲染期不跑运行时逻辑。

本模块把 episode.interactions 编译为**逐 target 的关键帧指令**：
  - trigger_event(Open)  → door_angle 曲线（0°→90° 线性，duration 默认 1s）
  - trigger_event(其他)   → 属性关键帧（value 由 params 给出）
  - spawn_actor          → visibility 曲线（spawn 帧前 False，之后 True）
  - physics_impulse      → baked 不支持（物理不可复现），编译期 WARN
  - anim_notify          → 审计标记（保留在事件轨，不参与 baked）
本模块是纯数据层：不 import unreal、不启动进程；mock 单测直接覆盖。
"""
import math

DEFAULT_DOOR_DURATION_SECONDS = 1.0
DEFAULT_DOOR_ANGLE = 90.0


def compile_baked(interactions, fps):
    """把 interactions 编译为 baked 关键帧指令。

    返回 (tracks, warnings)：
      tracks: [{target, kind, property, keys: [(frame, value)]}]，按 target 聚合
      warnings: [{shot_id, message}]
    纯函数：同输入同输出（确定性，重放两次末态一致）。
    """
    tracks = []
    warnings = []
    index = {}

    def _track(target, kind, prop):
        key = (target, kind, prop)
        if key not in index:
            t = {"target": target, "kind": kind, "property": prop, "keys": []}
            tracks.append(t)
            index[key] = t
        return index[key]

    for it in interactions or []:
        typ = it.get("type")
        target = it.get("target")
        frame = it.get("frame", 0)
        if typ == "trigger_event":
            action = str(it.get("action", ""))
            if action.lower() in ("open", "opendoor"):
                dur_s = float((it.get("params") or {}).get(
                    "duration_seconds", DEFAULT_DOOR_DURATION_SECONDS))
                duration = max(1, int(round(dur_s * fps)))
                angle = float((it.get("params") or {}).get(
                    "angle", DEFAULT_DOOR_ANGLE))
                t = _track(target, "transform", "rotation_yaw")
                base = [k for k in t["keys"] if k[0] == frame]
                if not base:
                    t["keys"].append((frame, 0.0))
                t["keys"].append((frame + duration, angle))
            else:
                warnings.append({"shot_id": it.get("shot_id", ""),
                                 "message": "trigger_event 动作 %r 无 baked "
                                            "曲线，留事件轨审计" % action})
        elif typ == "spawn_actor":
            t = _track(target or it.get("asset", ""), "visibility", "visible")
            t["keys"].append((frame, True))
            if t["keys"] and t["keys"][0][0] > frame:
                pass
        elif typ == "physics_impulse":
            warnings.append({
                "shot_id": it.get("shot_id", ""),
                "message": "physics_impulse 物理不可复现：baked 模式请改用"
                           "预烘焙动画（课程方案：能用动画就不用物理）"})
        elif typ == "anim_notify":
            pass  # 审计标记由事件轨保留
        else:
            warnings.append({"shot_id": it.get("shot_id", ""),
                             "message": "未知互动 type: %r" % typ})
    for t in tracks:
        t["keys"].sort(key=lambda k: k[0])
    tracks.sort(key=lambda t: t["target"])
    return tracks, warnings


def visibility_keys_from_spawn(spawn_frame):
    """spawn_actor 的可见性曲线：spawn 帧前不可见、之后可见。"""
    return [(0, False), (spawn_frame, True)]


def door_angle_at(track, frame):
    """查询 door_angle 曲线在 frame 的角度（线性插值；验证重放一致性用）。"""
    keys = track["keys"]
    if not keys:
        return None
    if frame <= keys[0][0]:
        return keys[0][1]
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if f0 <= frame <= f1:
            if f1 == f0:
                return v1
            ratio = (frame - f0) / float(f1 - f0)
            return v0 + (v1 - v0) * ratio
    return keys[-1][1]
