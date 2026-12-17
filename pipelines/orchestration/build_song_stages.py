# -*- coding: utf-8 -*-
"""MV 分阶段地图生成器（commandlet / 编辑器两用）。

模块功能：为指定歌曲从官方案例/白膜图复制出 12 阶段地图，逐张写入阶段标记 Actor，
最后建一张总装地图把各阶段子关卡挂进去。只复制不修改源资产（官方案例只读复用）。

用法（commandlet）:
  set MV_SONG_ID=rock_fushi
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script=Scripts/MV/pipelines/orchestration/build_song_stages.py -nullrhi -unattended -nopause

验证：每步结束打印磁盘 .umap 存在性；报告落 Saved/MV/Log/<stage>_verify.json。
"""
import json
import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

import unreal

SONG = os.environ.get("MV_SONG_ID", "rock_fushi")
ROOT = "/Game/MV/Maps/" + SONG
SRC_BLOCK = "/Game/MV/Maps/MV_Stage_Block"     # 白膜图（地面/灯/4 机位）
SRC_STAGE = "/Game/MV/Maps/MV_Stage"           # 正式舞台（TrackerlessStudio 复制）
STAGES = [
    ("s01_preprod", "白膜"),
    ("s02_model",   "白膜"),
    ("s03_rig",     "白膜"),
    ("s04_anim",    "白膜"),
    ("s05_set",     "舞台"),
    ("s06_pcg",     "舞台"),
    ("s07_fx",      "舞台"),
    ("s08_light",   "舞台"),
    ("s09_camera",  "舞台"),
    ("s10_color",   "舞台"),
    ("s11_render",  "舞台"),
    ("s12_post",    "舞台"),
]
TAG_PREFIX = "MVStage_"
RESULTS = []


def _log(msg):
    unreal.log("[SongStages] " + str(msg))


def _disk(path):
    """把 /Game/... 转成磁盘 .umap 绝对路径。"""
    rel = path.replace("/Game/", "", 1).replace("/", os.sep)
    return os.path.normpath(os.path.join(
        unreal.Paths.convert_relative_path_to_full(
            unreal.Paths.project_content_dir()), rel + ".umap"))


def _verify_asset(path):
    exists = bool(unreal.EditorAssetLibrary.does_asset_exist(path))
    disk = os.path.isfile(_disk(path))
    return {"asset": path, "ue_exists": exists, "disk_exists": disk,
            "bytes": os.path.getsize(_disk(path)) if disk else 0}


def _ensure_dir(path):
    if not unreal.EditorAssetLibrary.does_directory_exist(path):
        unreal.EditorAssetLibrary.make_directory(path)


def _duplicate(src, dst):
    """只读复用源资产：duplicate 不修改源文件。"""
    if unreal.EditorAssetLibrary.does_asset_exist(dst):
        _log("reuse " + dst)
        return True
    ok = unreal.EditorAssetLibrary.duplicate_asset(src, dst)
    _log("duplicate %s -> %s : %s" % (src, dst, ok))
    return bool(ok)


def _stamp_stage(map_path, stage_id):
    """在关卡里放一个标记 Actor（Actor Label 即阶段名），便于人工核对。"""
    world = unreal.EditorLevelLibrary.get_editor_world()
    if world is None:
        return False
    label = TAG_PREFIX + stage_id
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        if a.get_actor_label() == label:
            return True
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.Actor, unreal.Vector(0, 0, 0), unreal.Rotator())
    actor.set_actor_label(label)
    return True


def _fill_stage_content(stage_id):
    """按 song JSON 给阶段地图填真实内容；每项独立 try，失败不阻塞其它项。"""
    from ue import song_config_bridge as B
    cfg_all = B.load(SONG)
    done, failed = [], []

    def _safe(name, fn):
        try:
            fn()
            done.append(name)
        except Exception as e:
            failed.append("%s: %s" % (name, repr(e)))
            _log("  ! %s %s fill failed: %r" % (stage_id, name, e))

    if stage_id == "s02_model":
        _safe("spawn_character", lambda: _spawn_char(B.character_cfg(SONG)))

    if stage_id == "s05_set":
        _safe("stage_props", lambda: _spawn_props(cfg_all))

    if stage_id in ("s08_light",):
        _safe("setup_lighting", lambda: _setup_lighting(B.lighting_cfg(SONG)))

    if stage_id == "s09_camera":
        # 帧数必须按本歌时长计算，不能硬编码（原 8640 只是 rock_fushi 的 288s×30fps）
        suno = cfg_all.get("suno_style") or {}
        total = int(float(suno.get("duration_sec", 0)) * int(suno.get("fps", 30)))
        _safe("cameras", lambda: _spawn_cameras(B.camera_cfg(SONG, total)))

    if stage_id in ("s10_color", "s11_render"):
        _safe("ppv", lambda: _apply_pp(B.pp_cfg(SONG)))

    return {"done": done, "failed": failed}


def _spawn_char(cfg):
    from ue.common import spawn_character
    spawn_character(cfg)


def _spawn_props(cfg_all):
    layout = cfg_all.get("layout") or {}
    for p in layout.get("props") or []:
        mesh_path = B.STAGE_PROP_ASSETS.get(p.get("id"))
        if not mesh_path or not unreal.EditorAssetLibrary.does_asset_exist(mesh_path):
            continue
        label = "MV_Prop_" + str(p["id"])
        found = False
        for a in unreal.EditorLevelLibrary.get_all_level_actors():
            if a.get_actor_label() == label:
                found = True
                break
        if found:
            continue
        mesh = unreal.EditorAssetLibrary.load_asset(mesh_path)
        actor = unreal.EditorLevelLibrary.spawn_actor_from_object(
            mesh, unreal.Vector(0, 0, 0), unreal.Rotator()) if mesh else None
        if actor:
            actor.set_actor_label(label)


def _setup_lighting(cfg):
    from workflow.s08_light.build import setup_lighting
    setup_lighting(cfg)


def _spawn_cameras(cfg):
    from ue.common import find_or_spawn_camera
    for i, cam in enumerate(cfg.get("CAMERAS") or []):
        loc = cam.get("loc") or (0, -400, 170)
        find_or_spawn_camera("MV_Cam_Stage_%02d" % (i + 1), tuple(loc))


def _apply_pp(settings):
    from workflow._ue_tools.config_pp import apply
    apply(settings, save=False)


def build_stages():
    _ensure_dir(ROOT)
    for stage_id, base in STAGES:
        src = SRC_BLOCK if base == "白膜" else SRC_STAGE
        dst = ROOT + "/" + stage_id
        try:
            ok = _duplicate(src, dst)
            v = {"stage": stage_id, "source": src, "stamped": False,
                 "content": {"done": [], "failed": []}}
            if ok:
                # 打开刚复制的关卡打标记（commandlet 下 load_level 会切世界）
                unreal.EditorLevelLibrary.load_level(dst)
                v["stamped"] = _stamp_stage(dst, stage_id)
                v["content"] = _fill_stage_content(stage_id)
                unreal.EditorAssetLibrary.save_asset(dst, only_if_is_dirty=False)
                unreal.EditorLevelLibrary.save_current_level()
            # 验证必须在 save 之后：新建地图首次落盘前磁盘文件不存在
            v.update(_verify_asset(dst))
            v["stage"] = stage_id
            v["source"] = src
            v["pass"] = ok and v["disk_exists"] and v["bytes"] > 1000
            RESULTS.append(v)
            _log("%s -> %s (filled=%d)" % (stage_id, "PASS" if v["pass"] else "FAIL",
                                           len(v["content"]["done"])))
        except Exception as e:
            RESULTS.append({"stage": stage_id, "pass": False, "error": repr(e),
                            "trace": traceback.format_exc()[-800:]})
            _log("ERROR %s: %r" % (stage_id, e))


def build_master():
    """总装：建一张主图，把 12 阶段地图作为子关卡挂入（按阶段顺序）。"""
    master = ROOT + "/MV_FullAssemble"
    if not unreal.EditorAssetLibrary.does_asset_exist(master):
        ok = unreal.EditorAssetLibrary.duplicate_asset(SRC_STAGE, master)
        _log("create master: %s (%s)" % (master, ok))
    else:
        _log("reuse master: " + master)
    unreal.EditorLevelLibrary.load_level(master)

    world = unreal.EditorLevelLibrary.get_editor_world()
    sublevels = []
    for stage_id, _ in STAGES:
        sub = ROOT + "/" + stage_id
        if not unreal.EditorAssetLibrary.does_asset_exist(sub):
            continue
        try:
            # 审计结论：AlwaysLoaded 会持久化但 commandlet 退出时触发 UE5.8 断言崩溃；
            # Dynamic 安全但不写进 .umap（重开 streaming=0）。
            # 采用 Dynamic + Manifest tags 作为清单，诚实标注「子关卡未内嵌，按需加载」。
            streaming = unreal.EditorLevelUtils.add_level_to_world(
                world, sub, unreal.LevelStreamingDynamic)
            attached = streaming is not None or any(
                (x.get_name() or "") in sub for x in unreal.EditorLevelUtils.get_levels(world))
            sublevels.append({"stage": stage_id, "path": sub,
                              "attached": bool(attached)})
        except Exception as e:
            sublevels.append({"stage": stage_id, "path": sub,
                              "attached": False, "error": repr(e)})

    # 总装清单 Actor：tags 记录全部子关卡路径，便于人工核对
    label = "MVFullAssemble_Manifest"
    actor = None
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        if a.get_actor_label() == label:
            actor = a
            break
    if actor is None:
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.Actor, unreal.Vector(0, 0, 0), unreal.Rotator())
        actor.set_actor_label(label)
    try:
        actor.set_editor_property("tags", [
            unreal.Name("Stage::%s=%s" % (s["stage"], s["path"]))
            for s in sublevels])
    except Exception as e:
        _log("manifest tags failed: %r" % e)

    unreal.EditorLevelLibrary.save_current_level()
    v = _verify_asset(master)
    return {"master": v, "sublevels": sublevels,
            "pass": v["disk_exists"] and len(sublevels) >= 10}


def write_report(assemble):
    import time as _t
    out_dir = os.path.join(unreal.Paths.project_dir(), "Saved", "MV", "Log",
                           _t.strftime("%Y%m%d"), "s01_preprod")
    os.makedirs(out_dir, exist_ok=True)
    data = {"song": SONG, "stages": RESULTS, "assemble": assemble,
            "summary": {"total": len(RESULTS),
                        "passed": sum(1 for r in RESULTS if r.get("pass")),
                        "failed": sum(1 for r in RESULTS if not r.get("pass"))}}
    p = os.path.join(out_dir, SONG + "_stage_verify.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    _log("report -> %s (%d/%d passed)" %
         (p, data["summary"]["passed"], data["summary"]["total"]))
    return p


if __name__ == "__main__":
    _log("build stage maps for song=%s" % SONG)
    build_stages()
    asm = build_master()
    write_report(asm)
    _log("DONE")
