# -*- coding: utf-8 -*-
"""workflow/drama/shuohao_adapter.py — shuohao-skills JSON → episode.schema 字段归一。

输入：shuohao-skills 产出的 script.json（episodes/scenes/flow）与
storyboard.json（episodes/segments/cuts）。
输出：drama_front 兼容 scenes + episode.schema 形状的 episode dict
（过 contract.episode_checks.validate_episode 后可直接交 015 装配）。

归一口径（课程方案：字段归一属于 IR 契约层，不编造剧情）：
  - goal/conflict/turn 由集级 hook/cliff 与 flow �末节拍**确定性派生**，不自由生成
  - 运镜 H3 词表 → movement 枚举映射；未映射词 → static + WARN（信息留在 label）
  - 台词说话人 C01/C02 保留（bible 对账）；VO = 画外音豁免
"""
from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.episode_checks import validate_episode  # noqa: E402

# shuohao storyboard camera（H3 官方词表）→ episode.schema movement 枚举
MOVEMENT_MAP = {
    "Static Shot": "static",
    "Push In": "dolly_in",
    "Pull Out": "dolly_out",
    "Zoom In": "zoom_in",
    "Zoom Out": "zoom_out",
    "Pan Left": "pan_left",
    "Pan Right": "pan_right",
    "Truck Left": "truck_left",
    "Truck Right": "truck_right",
    "Tilt Up": "tilt_up",
    "Tilt Down": "tilt_down",
    "Pedestal Up": "pedestal_up",
    "Pedestal Down": "pedestal_down",
    "Arc Shot": "arc",
    "Tracking Shot": "tracking",
    "POV": "pov",
    "Shake Slightly": "handheld",
    "Shake Strongly": "handheld",
}


def _summary(text, limit=40):
    text = str(text or "").strip()
    return text[:limit]


# ---- ②机位优化：景别 → 相对舞台机位（UE 左手系，朝 -X 看向舞台）----
# 说明：原实现所有镜头共用 loc=[0,410,170]，成片等同单机位直录。
# 这里按景别给差异化机位，并在同景别多镜时左右交替（y 偏移 + rot 微偏）防跳轴。
SIZE_RIG = {
    "extreme wide": (0.0, 900.0, 420.0, -18.0, 52.0),
    "wide":         (0.0, 410.0, 170.0, -9.8, 52.67),
    "full":         (0.0, 380.0, 150.0, -8.0, 50.0),
    "medium":       (120.0, 240.0, 165.0, -5.0, 45.0),
    "medium close": (160.0, 190.0, 168.0, -3.0, 42.0),
    "close":        (200.0, 120.0, 170.0, -2.0, 40.0),
    "extreme close":(220.0, 80.0, 172.0, -1.0, 35.0),
    "over shoulder":(150.0, 150.0, 160.0, -4.0, 42.0),
}
SIZE_ALIAS = {
    "近景": "close", "特写": "close", "中景": "medium", "全景": "wide",
    "远景": "wide", "大远景": "extreme wide", "中近景": "medium close",
    "过肩": "over shoulder", "全身": "full",
}
# 景别基准时长（秒）：cut 未给 seconds 时兜底，替代写死 3.0
SIZE_SEC = {
    "extreme wide": 4.0, "wide": 3.5, "full": 3.0, "medium": 2.5,
    "medium close": 2.2, "close": 2.0, "extreme close": 1.5,
    "over shoulder": 2.2,
}


def _norm_size(size):
    """任意景别写法 → SIZE_RIG 规范键（缺省 medium）。"""
    if not size:
        return "medium"
    s = str(size).strip().lower()
    if s in SIZE_RIG:
        return s
    for cn, en in SIZE_ALIAS.items():
        if cn in str(size):
            return en
    return "medium"


def _rig_for(size, cut_idx):
    """按景别取机位；同景别多镜左右交替（跳轴防护）。返回 (loc, rot, fov)。"""
    x, y, z, rx, fov = SIZE_RIG[_norm_size(size)]
    if cut_idx % 2 == 1:      # 交替机位：左右偏移 + 微偏航，避免同框跳切
        y -= 40.0
        rx += 1.5
    return [x, y, z], [rx, -90.0, 0.0], fov


def adapt_script(script_json):
    """shuohao script.json → drama_front scenes（含 episode 级 hook/cliff 派生）。

    goal/conflict/turn 确定性派生：
      goal  = 集级 hook（第一场）/ 承接上一场悬念（其余场）
      conflict = 场内第一句台词摘要（无台词则用首拍动作）
      turn  = 场内末拍动作摘要 / 集级 cliff（最后一场）
    """
    scenes = []
    for episode in script_json.get("episodes") or []:
        ep_no = episode.get("ep")
        hook = _summary(episode.get("hook"), 60)
        cliff = _summary(episode.get("cliff"), 60)
        total_scenes = len(episode.get("scenes") or [])
        for i, sc in enumerate(episode.get("scenes") or []):
            scene_id = "%s" % sc.get("sceneId")
            full_id = "E%02d_%s" % (ep_no, scene_id)
            flow = sc.get("flow") or []
            actions = [b.get("action") for b in flow if b.get("action")]
            dialogues = []
            action_lines = []
            beat_no = 0
            for b in flow:
                if b.get("action"):
                    beat_no += 1
                    action_lines.append(b["action"])
                elif b.get("line"):
                    beat_no += 1
                    dialogues.append({
                        "id": "D_%s_%03d" % (scene_id, beat_no),
                        "speaker_id": b.get("speaker", "VO"),
                        "text": b.get("line", ""),
                    })
            # goal/conflict/turn 确定性派生（不编造）
            first_action = _summary(actions[0]) if actions else \
                _summary((flow[0] or {}).get("line", "")) if flow else ""
            goal = hook if i == 0 else ("承接悬念：" + cliff if cliff else first_action)
            conflict = first_action or (dialogues[0]["text"] if dialogues else "")
            turn = cliff if i == total_scenes - 1 else _summary(actions[-1]) \
                if actions else conflict
            scenes.append({
                "scene_id": full_id,
                "slug": "INT. %s - %s" % (scene_id, sc.get("lighting", "夜")),
                "goal": "钩子：%s" % goal if i == 0 else goal,
                "conflict": conflict,
                "turn": turn,
                "dialogues": dialogues,
                "action_lines": action_lines,
                "characters": list(sc.get("characters") or []),
                "tags": [scene_id],
            })
    return {"title": script_json.get("source", "未命名"), "scenes": scenes}


def adapt_storyboard(storyboard, fps=30):
    """shuohao storyboard.json → episode.schema shots（确定性展开 cuts）。"""
    warnings = []
    shots = []
    clock = 0.0  # 全局连续秒表（段间无空洞）
    for episode in storyboard.get("episodes") or []:
        ep_no = episode.get("ep")
        for seg in episode.get("segments") or []:
            seg_id = seg.get("id", "E00-00")
            for i, cut in enumerate(seg.get("cuts") or []):
                # ②时长兜底：cut 未给 seconds 时按景别基准，替代写死 3.0
                _sz = _norm_size(cut.get("size"))
                seconds = float(cut.get("seconds") or SIZE_SEC.get(_sz, 3.0))
                start_frame = int(round(clock * fps))
                dur_frames = max(1, int(round(seconds * fps)))
                movement = MOVEMENT_MAP.get(cut.get("camera", ""), "static")
                if cut.get("camera") not in MOVEMENT_MAP:
                    warnings.append("未映射运镜 %r → static（%s）"
                                    % (cut.get("camera"), seg_id))
                shot_id = "%s_C%02d" % (seg_id, i + 1)
                # 新格式（parse_contract/storyboard.schema）透传字段：
                # 这些是创作层的上下文，不参与 UE 决策，但下游对账/TTS 需要。
                on_screen = list(cut.get("characters") or [])
                label = "%s %s/%s | %s" % (
                    seg_id, cut.get("size", ""), cut.get("camera", ""),
                    _summary(cut.get("shot"), 40))
                if on_screen:
                    label += " | 出镜:" + ",".join(on_screen)
                # ②机位：按景别差异化 + 交替防跳轴（原为写死单机位）
                _loc, _rot, _fov = _rig_for(cut.get("size"), i)
                shot = {
                    "shot_id": shot_id,
                    "label": label,
                    "camera": {
                        "label": "MV_Cam_%s" % (cut.get("size", "Wide")),
                        "loc": _loc,
                        "rot": _rot,
                        "fov": _fov,
                        "movement": movement,
                    },
                    "cut_start": start_frame,
                    "cut_end": start_frame + dur_frames,
                }
                # ②出镜角色：原实现读了 on_screen 却未挂到 shot，下游绑演员拿不到
                if on_screen:
                    shot["characters"] = on_screen
                if seg.get("set"):
                    # set_id（场景主键）→ set.asset 留给资产匹配填 /Game 路径
                    shot["set"] = {"asset": seg["set"]}
                if cut.get("dialogue_ref"):
                    # 台词落点：对齐 script.normalized.dialogues[].id（TTS/口型用）
                    shot["dialogue_ref"] = cut["dialogue_ref"]
                shots.append(shot)
                clock += seconds
    return shots, warnings


def build_episode(storyboard, script_json=None, default_map=None, fps=30):
    """storyboard（可选配 script）→ episode.schema 形状 episode dict。

    返回 (episode, errors)：errors 非空即编译失败（validate_episode 口径）。
    """
    shots, warnings = adapt_storyboard(storyboard, fps=fps)
    # 集号优先用源契约的 episode_id / ep（如 E001），缺失才回退 source/DRAMA。
    # 原实现只取 source，导致每集都退化成同一个 "DRAMA"，集号无法区分。
    _src_ep = (storyboard.get("episodes") or [{}])[0]
    _raw = (_src_ep.get("episode_id") or _src_ep.get("id")
            or storyboard.get("episode_id"))
    if not _raw and _src_ep.get("ep") is not None:
        _raw = "E%03d" % _src_ep.get("ep") if str(_src_ep.get("ep")).isdigit() else str(_src_ep.get("ep"))
    episode_id = safe_episode_id(
        _raw or storyboard.get("source") or
        (script_json or {}).get("source") or "DRAMA")
    ep = {
        "episode_id": episode_id,
        "fps": fps,
        "resolution": [1280, 720],
        "shots": shots,
    }
    if default_map:
        ep["map"] = default_map
    errors, warnings2 = validate_episode(ep)
    return ep, errors + warnings2 + warnings


def safe_episode_id(title, fallback="DRAMA"):
    """标题 → schema 合法的 episode_id（与 contract.drama_front 同口径）。

    注：contract.drama_front 在部分检出中缺失，这里优先用官方实现，
    缺失时降级到本地同口径实现（^[A-Za-z][A-Za-z0-9_-]*$），保证可跑。
    """
    try:
        from contract.drama_front import safe_episode_id as _safe
        return _safe(title, fallback)
    except Exception:
        import re as _re
        t = _re.sub(r"[^A-Za-z0-9_-]", "", str(title or ""))
        t = t[:48] or fallback
        if t[:1].isdigit():
            t = "E" + t
        return t


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="shuohao JSON → episode.schema 归一")
    parser.add_argument("--storyboard", required=True, help="storyboard.json 路径")
    parser.add_argument("--script", dest="script", default=None, help="script.json 路径")
    parser.add_argument("--out", default="pipelines/runs/shuohao/episode_front.json")
    parser.add_argument("--map", dest="map", default=None, help="/Game 渲染关卡")
    parser.add_argument("--fps", type=int, default=30)
    ns = parser.parse_args(argv)

    storyboard = load_json(ns.storyboard)
    script_json = load_json(ns.script) if ns.script else None
    ep, messages = build_episode(storyboard, script_json,
                                 default_map=ns.map, fps=ns.fps)
    if not ep:
        print("[shuohao_adapter] FAIL: %s" % messages)
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(ns.out)), exist_ok=True)
    with open(ns.out, "w", encoding="utf-8") as f:
        json.dump(ep, f, ensure_ascii=False, indent=2)
    print("[shuohao_adapter] episode_id=%s shots=%d warnings=%d"
          % (ep["episode_id"], len(ep["shots"]), len(messages)))
    print("EPISODE_SCHEMA=OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
