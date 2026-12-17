# -*- coding: utf-8 -*-
"""通用绑定: 按 outfit_map.json 逐歌在 GUI 编辑器会话内绑活体角色 + 动画轨 + 全量保存。

铁律背景: -game 渲染只解析「actor 与绑定在同一会话创建并落盘」的 Possessable,
因此本脚本必须在 GUI 编辑器 Python 控制台执行 (绑定磁盘活体 actor 才能被渲染会话解析)。

用法 (编辑器控制台):
    exec(open(r'<工程根>/Scripts/MV/pipelines/bindings/bind_song_characters.py',
              encoding='utf-8').read())

规则:
  - 关卡里按 actor_label 找活体 SkeletalMeshActor; 找不到则跳过该歌并记录
  - 动画: ANIM_PRESETS 按 anim_preset 选资产; 资产不存在则只绑角色不铺轨(记录 WARN)
  - 幂等: 重建绑定前先删同名旧绑定
"""
import json
import os

import unreal

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
SECX = unreal.MovieSceneSectionExtensions

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "..", "..", "..", ".."))
TOOLS = os.path.join(PROJ, "Scripts", "MV")
OUTFIT_MAP = os.path.join(TOOLS, "contract", "outfit_map.json")
FPS = 30

# anim_preset -> GASP 动画资产 (占位铺片用; 后续按风格扩充)
# CC5/ARP 角色: 动画从该角色 Anim 库取 (S5 批量重定向产物, 绑角色自身骨架)
ANIM_PRESETS = {
    "battle": "M_Neutral_Walk_Loop_F",
    "sweet": "LookAtPOI_test_relaxed_idle_loop",
    "lyric": "LookAtPOI_test_relaxed_idle_loop",
    "mmd_dance": "M_Neutral_Walk_Loop_F",
}
# 歌曲总帧数 (与 sections.json 一致; 由 to_frames 的 fps*duration 决定)
SONG_TOTAL = {
    "秦王破阵歌": 5751,
    "青云之恋": 7861,
    "最初的翅膀": 7441,
    "彩虹节拍": 6426,
}

try:
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
except Exception:
    world = unreal.EditorLevelLibrary.get_editor_world()


def find_actor(world, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.SkeletalMeshActor):
        if a.get_actor_label() == label:
            return a
    return None


with open(OUTFIT_MAP, encoding="utf-8") as f:
    outfits = json.load(f)

log_lines = []
for song, cfg in outfits.items():
    if not isinstance(cfg, dict):
        continue
    if cfg.get("anim_status") == "pending_retarget" and not cfg.get("char_mesh", "").startswith("/Game/CC5/"):
        log_lines.append({"song": song,
                          "status": "SKIP(MMD/旧角色无重定向动画, 不挂 GASP 动画)"})
        continue
    label = cfg.get("actor_label")
    char_mesh = cfg.get("char_mesh")
    preset = cfg.get("anim_preset", "lyric")
    total = SONG_TOTAL.get(song, 6426)
    entry = {"song": song, "actor_label": label, "char_mesh": char_mesh}
    if not label or not char_mesh:
        entry["status"] = "SKIP(组合表缺 actor_label/char_mesh)"
        log_lines.append(entry)
        continue
    if char_mesh.startswith("/Game/HumGen/") and "<" in char_mesh:
        entry["status"] = "SKIP(组合表角色名为占位符, HG 导出后回填)"
        log_lines.append(entry)
        continue

    actor = find_actor(world, label)
    if actor is None:
        # 尝试按角色 mesh 生成 (仅编辑器会话执行本脚本时安全)
        mesh = unreal.load_asset(char_mesh)
        if mesh is None:
            entry["status"] = "SKIP(关卡无 actor 且 mesh 加载失败: %s)" % char_mesh
            log_lines.append(entry)
            continue
        actor = unreal.EditorLevelLibrary.spawn_actor_from_object(mesh, unreal.Vector(280.0, 0.0, 20.0), unreal.Rotator(0, 0, 0))
        actor.set_actor_label(label)
        entry["spawned"] = True
    entry["actor"] = actor.get_path_name()

    anim_name = ANIM_PRESETS.get(preset)
    # 动画路径: CC5/ARP 角色走自身 Anim 库 (S5 重定向产物, 绑角色骨架); MMD 角色走 Fritia 库
    if char_mesh.startswith("/Game/CC5/"):
        anim_path = "/Game/CC5/%s/Anim/%s" % (label, anim_name)
    else:
        anim_path = "/Game/Characters/Motions/Retargeted_GASP_To_Fritia/%s" % anim_name
    anim = unreal.load_asset(anim_path) if anim_name else None

    seq_path = "/Game/MV/Sequences/%s/Sections/MV_Master_Fritia" % song
    if not unreal.EditorAssetLibrary.does_asset_exist(seq_path):
        seq_path = "/Game/MV/Sequences/%s/MV_Master_%s" % (song, label)
    seq = unreal.load_asset(seq_path)
    if seq is None:
        entry["status"] = "SKIP(找不到 Master 序列)"
        log_lines.append(entry)
        continue

    # 删旧同名绑定
    removed = 0
    for b in list(SEQX.get_bindings(seq)):
        try:
            if b.get_name() == label:
                SEQX.remove_possessable(seq, b)
                removed += 1
        except Exception:
            pass
    # 绑活体 actor
    b = SEQX.add_possessable(seq, actor)
    try:
        b.set_name(label)
    except Exception:
        pass
    entry["removed_old_bindings"] = removed
    entry["binding"] = "OK"

    if anim is None:
        entry["anim"] = "WARN(无动画轨: %s 加载失败)" % anim_path
    else:
        track = b.add_track(unreal.MovieSceneSkeletalAnimationTrack)
        try:
            TRKX.set_display_name(track, "Dance")
        except Exception:
            pass
        sec = track.add_section()
        try:
            SECX.set_range(sec, 0, total)
        except Exception:
            pass
        try:
            params = sec.get_editor_property("params")
            params.set_editor_property("animation", anim)
            sec.set_editor_property("params", params)
            ok = sec.get_editor_property("params").get_editor_property("animation") is not None
        except Exception as e:
            ok = False
            entry["anim_err"] = repr(e)
        entry["anim"] = "OK(0..%d -> %s)" % (total, anim_path) if ok else "FAIL(动画未挂上)"
    log_lines.append(entry)
    unreal.EditorAssetLibrary.save_asset(seq_path)

unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)

print("==== BIND SONG CHARACTERS RESULT ====")
for e in log_lines:
    print("[BIND] %s" % json.dumps(e, ensure_ascii=False))
unreal.log("[BIND] done (%d songs)" % len(log_lines))

# 报告必写: 统一出口 Saved/MV/Log/<YYYYMMDD>/ (纪律三件套之一)
import sys
_MV_ROOT = os.path.join(PROJ, "Scripts", "MV")
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
try:
    from ue.log import write_report
    _report = "\n".join(json.dumps(e, ensure_ascii=False) for e in log_lines)
    _path = write_report("bind_song_characters.txt", _report)
    unreal.log("[BIND] report -> %s" % _path)
except Exception as _e:
    unreal.log("[BIND] WARN 报告落盘失败: %s" % _e)
