# -*- coding: utf-8 -*-
"""
冒烟验证: UE 内置模型(UE4 人偶) + MorroMotion 舞蹈动作, 不做重定向。
验证链: 加载网格/动画 → 校验动画骨架匹配 → 建测试主序列 → 绑角色 → 绑动画轨。
产出: /Game/MV/NativeTest/Sequences/MV_NativeTest
运行 (先关闭 GUI 编辑器):
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -nullrhi -unattended -nopause
"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)


import unreal

MESH = "/Game/MorroMotion/Mannequin/Character/Mesh/SK_Mannequin"
SKELETON = "/Game/MorroMotion/Mannequin/Character/Mesh/UE4_Mannequin_Skeleton"
DANCE = "/Game/MorroMotion/Animations/Dance_MoCap_01/Anim_High_Rhythm_Dance_01"
STAGE_MAP = "/Game/Maps/MV_Stage"
SEQ_PATH = "/Game/MV/NativeTest/Sequences/MV_NativeTest"
ACTOR_LABEL = "UE4Mannequin"
FPS = 30

DETAIL = []
RESULTS = []


def log(msg):
    DETAIL.append(str(msg))
    print("[Smoke] %s" % msg)


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            try:
                r = fn(*a, **kw)
                RESULTS.append((name, True, "OK"))
                return r
            except Exception:
                import traceback
                traceback.print_exc()
                RESULTS.append((name, False, "see log"))
                return None
        return wrapped
    return deco


@step("load assets & check skeleton match")
def load_assets():
    mesh = unreal.EditorAssetLibrary.load_asset(MESH)
    anim = unreal.EditorAssetLibrary.load_asset(DANCE)
    if not mesh or not anim:
        raise RuntimeError("mesh or anim missing")
    skel = None
    for prop in ("skeleton", "target_skeleton"):
        try:
            skel = anim.get_editor_property(prop)
            if skel:
                break
        except Exception:
            continue
    log("anim target skeleton: %s" % (skel.get_path_name() if skel else "None"))
    log("mesh class: %s" % mesh.get_class().get_name())
    if skel:
        want = unreal.EditorAssetLibrary.get_path_name(unreal.EditorAssetLibrary.load_asset(SKELETON))
        if skel.get_path_name() != want:
            log("WARN: anim skeleton != MorroMotion skeleton (%s)" % want)
    return mesh, anim


@step("load stage map")
def load_stage():
    sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    ok = sub.load_level(STAGE_MAP)
    log("load_level %s -> %s" % (STAGE_MAP, ok))
    if not ok:
        raise RuntimeError("load stage failed")
    return True


@step("spawn mannequin actor")
def spawn_actor(mesh):
    for a in unreal.GameplayStatics.get_all_actors_of_class(
            unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world(),
            unreal.Actor):
        if a.get_actor_label() == ACTOR_LABEL:
            log("reuse existing actor")
            return a
    loc = unreal.Vector(300.0, 0.0, 0.0)
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.SkeletalMeshActor, loc, unreal.Rotator())
    if not actor:
        raise RuntimeError("spawn failed")
    comp = actor.get_editor_property("skeletal_mesh_component")
    for prop in ("skeletal_mesh_asset", "skeletal_mesh"):
        try:
            comp.set_editor_property(prop, mesh)
            break
        except Exception:
            continue
    actor.set_actor_label(ACTOR_LABEL)
    log("spawned %s" % ACTOR_LABEL)
    return actor


@step("build test master sequence")
def build_seq(actor):
    unreal.EditorAssetLibrary.make_directory("/Game/MV/NativeTest/Sequences")
    seq = None
    if unreal.EditorAssetLibrary.does_asset_exist(SEQ_PATH):
        seq = unreal.EditorAssetLibrary.load_asset(SEQ_PATH)
        # 幂等: 清旧轨重建
        SEQX = unreal.MovieSceneSequenceExtensions
        for b in SEQX.get_bindings(seq):
            for t in list(b.get_tracks()):
                if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
                    b.remove_track(t)
    else:
        asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
        seq = asset_tools.create_asset("MV_NativeTest", "/Game/MV/NativeTest/Sequences",
                                        unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    if not seq:
        raise RuntimeError("sequence create/load failed")
    SEQX = unreal.MovieSceneSequenceExtensions
    SEQX.set_display_rate(seq, unreal.FrameRate(FPS, 1))
    SEQX.set_playback_start(seq, 0)
    SEQX.set_playback_end(seq, 30 * 10)  # 先 10 秒占位, 正式流水线再对齐音乐
    binding = SEQX.add_possessable(seq, actor)
    try:
        binding.set_name(ACTOR_LABEL)
    except Exception:
        pass
    anim = unreal.EditorAssetLibrary.load_asset(DANCE)
    track = None
    try:
        track = SEQX.add_track(seq, unreal.MovieSceneSkeletalAnimationTrack)
    except Exception:
        pass
    if track is None:
        track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    if track is None:
        raise RuntimeError("cannot add anim track")
    sec = track.add_section()
    dur = int(round(float(anim.get_editor_property("sequence_length")) * FPS))
    unreal.MovieSceneSectionExtensions.set_range(sec, 0, dur)
    params = sec.get_editor_property("params")
    params.set_editor_property("animation", anim)
    sec.set_editor_property("params", params)
    chk = sec.get_editor_property("params").get_editor_property("animation")
    log("anim section 0-%d attached=%s" % (dur, chk is not None))
    if chk is None:
        raise RuntimeError("anim attach failed")
    return seq


@step("save")
def save(seq):
    unreal.EditorAssetLibrary.save_asset(SEQ_PATH, only_if_is_dirty=False)
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log("saved")
    return True


def main():
    log("=" * 60)
    mesh, anim = load_assets()
    load_stage()
    actor = spawn_actor(mesh)
    seq = build_seq(actor)
    save(seq)
    log("-" * 60)
    for name, ok_, info in RESULTS:
        log("[%s] %s (%s)" % ("OK " if ok_ else "ERR", name, info))
    bad = [n for n, ok_, _ in RESULTS if not ok_]
    log("SMOKE %s (%d/%d)" % ("DONE" if not bad else "PARTIAL: %s" % bad,
                              len(RESULTS) - len(bad), len(RESULTS)))
    from mv_log import report_path
    with open(report_path("NativeSmoke_result.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(DETAIL))
    log("=" * 60)


main()
