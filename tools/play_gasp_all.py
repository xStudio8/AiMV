# -*- coding: utf-8 -*-
r"""GASP 全量动作自动演示：让角色把重定向动画逐个播放一遍，供人工检查。

模块功能：
  - 从 /Game/Characters/Motions/Retargeted_GASP 资产注册表枚举全部 AnimSequence
    （绑定 SKM_Manny_Skeleton，约 1879 支），生成播放队列；
  - GUI 编辑器内生成 SKM_Manny，单节点模式逐个自动播放（每段播完自动切下一段，
    段间停 0.3s），全程写进度报告；
  - commandlet（无 tick）下定时器不触发，脚本自然结束——请用 GASP_VALIDATE=1
    走校验模式（枚举 + 骨架匹配校验），或直接在 GUI 编辑器内运行。

运行方式:
  GUI 编辑器内 exec:
    exec(open(r'<MV>/tools/play_gasp_all.py',
              encoding='utf-8').read())
  可选环境变量: GASP_LIMIT=50（只播前 50 支）、GASP_PREFIX=Walk_（按资产名过滤）、
               GASP_VALIDATE=1（只校验不播放）
报告: Saved/MV/Log/<日期>/s04_anim/gasp_playall_report.txt
"""
import os
import sys
import time

import unreal

MV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log  # noqa: E402

SKM_MANNY = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
ANIM_ROOT = "/Game/Characters/Motions/Retargeted_GASP"
PAUSE = 0.3          # 段间停顿秒数
STAGE = "s04_anim"

_QUEUE = []
_STATE = {"i": -1, "started": 0.0, "cur_dur": 0.0,
          "comp": None, "done": False}
_TICK_DELEGATE = unreal.TimerDynamicDelegate()


def log(msg):
    unreal.log("[GaspPlayAll] %s" % msg)


def collect_anims():
    """资产注册表枚举 AnimSequence，按名称排序返回 [(名称, 包名)]。"""
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = ar.get_assets_by_path(ANIM_ROOT, recursive=True)
    rows = []
    for a in assets:
        if a.get_class().get_name() != "AnimSequence":
            continue
        rows.append((str(a.asset_name), str(a.package_name)))
    rows.sort()
    return rows


def spawn_player():
    """生成 SKM_Manny 并切到单节点动画模式，返回 SkeletalMeshComponent。"""
    mesh = unreal.load_asset(SKM_MANNY)
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SkeletalMeshActor, unreal.Vector(0, 0, 110),
        unreal.Rotator(0, 0, 0))
    actor.set_actor_label("GaspPlayAll_Manny")
    comp = None
    for c in actor.get_components_by_class(unreal.SkeletalMeshComponent):
        comp = c
        break
    comp.set_skeletal_mesh(mesh)
    comp.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
    return comp


def play_one(comp, pkg):
    """播放单支动画，返回 (时长, 错误)。"""
    anim = unreal.load_asset(pkg)
    if anim is None:
        return None, "资产加载失败"
    try:
        dur = float(anim.get_editor_property("sequence_length"))
    except Exception:
        dur = 1.0
    comp.play_animation(anim, False)
    comp.set_position(0.0, False)
    return dur, ""


def finish():
    _STATE["done"] = True
    try:
        mv_log.write_text("gasp_playall_report.txt", _STATE["lines"], stage=STAGE)
        log("报告已落盘: Log/<日期>/%s/gasp_playall_report.txt" % STAGE)
    except Exception as e:
        log("报告写盘失败: %r" % e)


def tick():
    """逐帧回调：当前段播够时长（+段间停顿）即切下一段；全放完收尾。"""
    if _STATE["done"]:
        return
    now = time.time()
    if now - _STATE["started"] < _STATE["cur_dur"] + PAUSE:
        unreal.SystemLibrary.k2_set_timer_for_next_callback(_TICK_DELEGATE)
        return
    _STATE["i"] += 1
    if _STATE["i"] >= len(_QUEUE):
        _STATE["lines"].append("SUMMARY played=%d/%d" % (len(_QUEUE), len(_QUEUE)))
        log("全部演示完成")
        finish()
        return
    name, pkg = _QUEUE[_STATE["i"]]
    dur, err = play_one(_STATE["comp"], pkg)
    if dur is None:
        _STATE["lines"].append("[FAIL] %s %s" % (name, err))
        _STATE["started"] = now
        _STATE["cur_dur"] = 0.0
    else:
        _STATE["started"] = now
        _STATE["cur_dur"] = dur
        _STATE["lines"].append("[%d/%d] %s dur=%.2fs" % (
            _STATE["i"] + 1, len(_QUEUE), name, dur))
    unreal.SystemLibrary.k2_set_timer_for_next_callback(_TICK_DELEGATE)


def start_playback():
    """编辑器下个 tick 由探针回调进入：生成角色并挂载逐帧驱动。"""
    _STATE["queue_len"] = len(_QUEUE)
    _STATE["comp"] = spawn_player()
    _STATE["lines"].append("mode=playback queue=%d" % len(_QUEUE))
    _STATE["lines"].append("提示: 点选 GaspPlayAll_Manny 按 F 聚焦视口即可观看")
    log("开始自动演示 %d 支动画（每段播完自动切下一段，结束后报告落盘）" % len(_QUEUE))
    _TICK_DELEGATE.bind_callable(tick)
    unreal.SystemLibrary.k2_set_timer_for_next_callback(_TICK_DELEGATE)


def run_validate(queue):
    """commandlet 模式：逐支加载校验骨架匹配，不做可视播放。"""
    lines = ["mode=validate queue=%d" % len(queue)]
    bad = 0
    for i, (name, pkg) in enumerate(queue):
        anim = unreal.load_asset(pkg)
        if anim is None:
            lines.append("[FAIL] %s 加载失败" % name)
            bad += 1
            continue
        try:
            skel = anim.get_editor_property("skeleton").get_path_name()
        except Exception:
            skel = "?"
        if "SKM_Manny_Skeleton" not in skel:
            lines.append("[WARN] %s 骨架异常: %s" % (name, skel))
            bad += 1
        if (i + 1) % 200 == 0:
            log("validate %d/%d" % (i + 1, len(queue)))
    lines.append("SUMMARY total=%d bad=%d" % (len(queue), bad))
    log("DONE validate: total=%d bad=%d" % (len(queue), bad))
    try:
        mv_log.write_text("gasp_playall_report.txt", lines, stage=STAGE)
    except Exception as e:
        log("报告写盘失败: %r" % e)


def main():
    limit = int(os.environ.get("GASP_LIMIT", "0") or 0)
    prefix = os.environ.get("GASP_PREFIX", "")
    validate = os.environ.get("GASP_VALIDATE", "0") == "1"

    global _QUEUE
    _QUEUE = collect_anims()
    if prefix:
        _QUEUE = [(n, p) for n, p in _QUEUE if n.startswith(prefix)]
    if limit > 0:
        _QUEUE = _QUEUE[:limit]
    if not _QUEUE:
        log("动画队列为空（检查 %s 与 GASP_PREFIX=%r）" % (ANIM_ROOT, prefix))
        return
    log("队列 %d 支（%s）" % (len(_QUEUE), ANIM_ROOT))

    if validate:
        run_validate(_QUEUE)
        return

    # GUI 下编辑器下个 tick 即回调 _start_playback 开始播放；
    # commandlet 无 tick，探针不触发，脚本自然结束（见头部说明）。
    probe = unreal.TimerDynamicDelegate()
    probe.bind_callable(start_playback)
    unreal.SystemLibrary.k2_set_timer_for_next_callback(probe)
    log("已请求编辑器定时器。若数秒内未开始播放，说明当前在 commandlet（无 tick），"
        "请改在 GUI 编辑器内运行，或设 GASP_VALIDATE=1 走校验模式。")


main()
