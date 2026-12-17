# -*- coding: utf-8 -*-
"""短剧逐镜计划 → drama 阶段任务挂接器。

消费 spec 012 数据链产物（不复制实现）：
  - drama-plan/v1（pipelines/drama/drama_handoff.py make）→ d00/d04/d06 阶段逐镜任务
  - lipsync-manifest/v1（workflow/s04_anim/lipsync）→ d05_Voice 口型任务
  - drama_sections.json（contract/drama_sections.py）→ 帧表对账基准

输出 stage-task/v1：每个阶段的 shots 子集，供 Blender check 脚本与
后续 produce 链消费。纯离线，不 import bpy/unreal。
"""
import json
import math
import os

TASK_SCHEMA = "drama-stage-task/v1"
PLAN_SCHEMA = "drama-plan/v1"
LIPSYNC_SCHEMA = "lipsync-manifest/v1"

# stage → plan shots 消费字段
STAGE_CONSUMES = {
    "d00_Plan": ("shot_id", "start_frame", "end_frame", "location", "camera"),
    "d04_Perf": ("shot_id", "start_frame", "end_frame", "characters"),
    "d05_Voice": ("shot_id", "start_frame", "end_frame", "dialogue"),
    "d06_Set": ("shot_id", "location"),
    "d09_Render": ("shot_id", "start_frame", "end_frame"),
}


class PlanLinkError(ValueError):
    """挂接失败：计划缺失或 schema 不符。"""


def load_plan(path):
    """读取并校验 drama-plan/v1；文件缺失/schema 不符显式失败。"""
    if not os.path.isfile(path):
        raise PlanLinkError("缺逐镜计划: %s" % path)
    with open(path, "r", encoding="utf-8") as fh:
        plan = json.load(fh)
    if not isinstance(plan, dict) or plan.get("schema") != PLAN_SCHEMA:
        actual = plan.get("schema") if isinstance(plan, dict) else type(plan).__name__
        raise PlanLinkError("schema 不符: 期望 %s 实得 %s"
                            % (PLAN_SCHEMA, actual))
    shots = plan.get("shots")
    if not isinstance(shots, list) or not shots:
        raise PlanLinkError("逐镜计划 shots 为空")
    fps = plan.get("fps")
    if not isinstance(fps, int) or isinstance(fps, bool) or fps <= 0:
        raise PlanLinkError("逐镜计划 fps 必须是正整数")
    seen = set()
    ends = []
    for shot in shots:
        if not isinstance(shot, dict):
            raise PlanLinkError("逐镜计划条目必须是对象")
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            raise PlanLinkError("逐镜计划缺 shot_id")
        if shot_id in seen:
            raise PlanLinkError("逐镜计划 shot_id 重复: %s" % shot_id)
        seen.add(shot_id)
        s, e = shot.get("start_frame"), shot.get("end_frame")
        if not isinstance(s, int) or not isinstance(e, int) or e <= s:
            raise PlanLinkError("逐镜帧区间非法: %s" % shot.get("shot_id"))
        ends.append(e)
    total = plan.get("total_frames")
    if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
        raise PlanLinkError("逐镜计划 total_frames 必须是正整数")
    if total < max(ends):
        raise PlanLinkError("逐镜计划 total_frames 小于镜头末帧: %s < %s"
                            % (total, max(ends)))
    return plan


def stage_tasks(plan, stage):
    """把 plan 裁剪成 stage 消费的任务视图；未知阶段显式失败。"""
    if stage not in STAGE_CONSUMES:
        raise PlanLinkError("未知阶段: %s" % stage)
    keys = STAGE_CONSUMES[stage]
    tasks = []
    for shot in plan["shots"]:
        task = {"shot_id": shot["shot_id"]}
        for key in keys:
            if key in shot:
                task[key] = shot[key]
        tasks.append(task)
    return {
        "schema": TASK_SCHEMA,
        "stage": stage,
        "fps": plan.get("fps", 30),
        "episode": plan.get("episode", ""),
        "total_frames": plan.get("total_frames", 0),
        "shots": tasks,
    }


def lipsync_jobs(manifest, stage="d05_Voice"):
    """把 lipsync-manifest/v1 转成 d05_Voice 任务（帧区间原样透传）。"""
    if not isinstance(manifest, dict) or manifest.get("schema") != LIPSYNC_SCHEMA:
        raise PlanLinkError("schema 不符: 期望 %s 实得 %s"
                            % (LIPSYNC_SCHEMA,
                               manifest.get("schema") if isinstance(manifest, dict) else manifest))
    jobs = manifest.get("jobs")
    if not isinstance(jobs, list):
        raise PlanLinkError("lipsync jobs 必须是数组")
    tasks = []
    seen = set()
    for index, job in enumerate(jobs):
        tag = "lipsync.jobs[%d]" % index
        if not isinstance(job, dict):
            raise PlanLinkError("%s 必须是对象" % tag)
        shot_id = job.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            raise PlanLinkError("%s 缺 shot_id" % tag)
        if shot_id in seen:
            raise PlanLinkError("%s shot_id 重复: %s" % (tag, shot_id))
        seen.add(shot_id)
        start, end = job.get("start_frame"), job.get("end_frame")
        if (not isinstance(start, int) or isinstance(start, bool)
                or not isinstance(end, int) or isinstance(end, bool)
                or end <= start):
            raise PlanLinkError("%s 帧区间非法: %s" % (tag, shot_id))
        tasks.append({
            "shot_id": shot_id,
            "start_frame": start,
            "end_frame": end,
            "wav": job.get("wav", ""),
            "out_anim": job.get("out_anim", ""),
        })
    return {
        "schema": TASK_SCHEMA,
        "stage": stage,
        "fps": manifest.get("fps", 30),
        "backend": manifest.get("backend", ""),
        "shots": tasks,
    }


def crosscheck_lipsync(plan, lipsync_task):
    """校验 lipsync 任务与 plan 的镜头/帧区间一致；返回错误列表。"""
    errors = []
    plan_by_id = {shot["shot_id"]: shot for shot in plan.get("shots", [])}
    seen = set()
    for job in lipsync_task.get("shots", []):
        shot_id = job.get("shot_id")
        if shot_id in seen:
            errors.append("lipsync 镜头重复: %s" % shot_id)
        seen.add(shot_id)
        plan_shot = plan_by_id.get(shot_id)
        if plan_shot is None:
            errors.append("lipsync 镜头不在 plan: %s" % shot_id)
            continue
        for key in ("start_frame", "end_frame"):
            if job.get(key) != plan_shot.get(key):
                errors.append("%s %s 不一致: lipsync=%s plan=%s"
                              % (shot_id, key, job.get(key), plan_shot.get(key)))
    return errors


def _sections_timeline(sections, fps, errors):
    """把 sections 的 duration_sec 按 plan fps 重定时；已是帧表则原样使用。"""
    if not isinstance(sections, dict):
        errors.append("sections 根节点必须是对象")
        return []
    shots = sections.get("shots")
    if not isinstance(shots, list):
        errors.append("sections.shots 必须是数组")
        return []
    rows = []
    cursor = 0
    for index, shot in enumerate(shots):
        tag = "sections.shots[%d]" % index
        if not isinstance(shot, dict):
            errors.append("%s 必须是对象" % tag)
            continue
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            errors.append("%s 缺 shot_id" % tag)
            continue
        duration = shot.get("duration_sec")
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            if not math.isfinite(duration) or duration <= 0:
                errors.append("%s.duration_sec 必须是有限正数" % tag)
                continue
            length = max(1, int(round(float(duration) * fps)))
            rows.append({"shot_id": shot_id, "start_frame": cursor,
                         "end_frame": cursor + length})
            cursor += length
            continue
        start, end = shot.get("start_frame"), shot.get("end_frame")
        if (isinstance(start, int) and not isinstance(start, bool)
                and isinstance(end, int) and not isinstance(end, bool)
                and end > start):
            rows.append({"shot_id": shot_id, "start_frame": start,
                         "end_frame": end})
            cursor = max(cursor, end)
            continue
        errors.append("%s 缺 duration_sec 或合法帧区间" % tag)
    return rows


def crosscheck(plan, sections, tolerance=0):
    """plan 与 drama_sections 帧表对账，按 plan fps 重定时后逐镜比较。

    sections 可为 DramaScript.dump 的 dict（用 duration_sec 重定时）或带
    start_frame/end_frame 的帧表视图；tolerance 是允许的帧差。
    返回错误列表；空列表 = 一致。
    """
    errors = []
    if not isinstance(tolerance, int) or isinstance(tolerance, bool) or tolerance < 0:
        return ["tolerance 必须是非负整数"]
    if not isinstance(plan, dict) or not isinstance(plan.get("shots"), list):
        return ["plan.shots 必须是数组"]
    fps = plan.get("fps", 30)
    if not isinstance(fps, int) or isinstance(fps, bool) or fps <= 0:
        return ["plan.fps 必须是正整数"]
    rows = _sections_timeline(sections, fps, errors)
    if errors:
        return errors

    plan_by_id = {}
    for index, shot in enumerate(plan["shots"]):
        if not isinstance(shot, dict):
            errors.append("plan.shots[%d] 必须是对象" % index)
            continue
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            errors.append("plan.shots[%d] 缺 shot_id" % index)
            continue
        if shot_id in plan_by_id:
            errors.append("plan shot_id 重复: %s" % shot_id)
            continue
        plan_by_id[shot_id] = shot

    for row in rows:
        shot_id = row["shot_id"]
        plan_shot = plan_by_id.get(shot_id)
        if plan_shot is None:
            errors.append("plan 缺镜头: %s" % shot_id)
            continue
        for key in ("start_frame", "end_frame"):
            got = plan_shot.get(key)
            if not isinstance(got, int) or isinstance(got, bool):
                errors.append("%s %s 不是整数: %r" % (shot_id, key, got))
            elif abs(got - row[key]) > tolerance:
                errors.append("%s %s 不一致: plan=%s sections=%s"
                              % (shot_id, key, got, row[key]))
    extra = set(plan_by_id) - {row["shot_id"] for row in rows}
    if extra:
        errors.append("sections 缺镜头: %s" % ",".join(sorted(extra)))
    return errors


def write_task(task, out_dir):
    """原子写阶段任务 JSON：drama_tasks/<stage>.json。"""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s.json" % task["stage"])
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(task, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path
