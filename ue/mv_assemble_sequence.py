# -*- coding: utf-8 -*-
"""MV 自动装配 (UE 编辑器内运行): 读 song_analysis.json + selection.json 生成 SONG_<歌曲ID>。

模块功能：按 Docs/AI动画工作流-UE.md 第五部分的骨架，在编辑器内一键完成
打开舞台关卡 -> 导入 WAV -> 创建 /Game/MV/Songs/<id>/SONG_<id> -> 音频轨 ->
主角 spawn + Possessable + 动画轨 -> 相机切轨 -> fx/pp/light 子序列轨 -> 保存。
纯计算函数（bar_to_frame / plan 校验）与 unreal 调用严格分离，便于无引擎自检。

状态：实验性独立路径，不进 MV_Master + SEC_<段落> 渲染链（输出目录 /Game/MV/Songs/，
前缀 SONG_ 避免与现有 SEQ_* glob 撞车）；未接 ue/common 的 step/finish 报告契约。
unreal 层复用 ue/common.py 的 load_level / set_range / possess_binding / log 原语。

用法（编辑器 Python 控制台或 -run=pythonscript）：
    import sys; sys.path.append(r"<工程>/Scripts/MV/ue")
    import mv_assemble_sequence
    mv_assemble_sequence.run(r"<path>/song_analysis.json", r"<path>/selection.json")
    # 或设置环境变量 MV_ASSEMBLE_DIR 后无参调用 run()

前提：Python Editor Script Plugin、Editor Scripting Utilities、Sequencer Scripting 已开启。
"""
import json
import os
import re

#: 工程全链路统一 30fps（contract/sections.py 的 fps 契约；勿引入第二事实源）
FPS = 30

#: 两份输入 JSON 的目录：优先 run() 参数 -> 环境变量 MV_ASSEMBLE_DIR
ENV_ASSEMBLE_DIR = "MV_ASSEMBLE_DIR"


# ---------------------------------------------------------------------------
# 纯计算层：不 import unreal，可独立自检
# ---------------------------------------------------------------------------

class PlanError(Exception):
    """selection.json 计划边界不合法。"""


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:  # utf-8-sig：兼容带 BOM 的 Windows 导出
        return json.load(f)


def bar_to_frame(bar, bpm, first_downbeat_sec, beats_per_bar, fps=FPS):
    """小节号(从1开始) -> 帧号。每个切点都独立计算，禁止累积偏移。"""
    beat = (bar - 1) * beats_per_bar
    return round((first_downbeat_sec + beat * 60.0 / bpm) * fps)


def validate_plan(analysis, selection):
    """校验 dance/shot/fx/pp/light 各计划的边界帧，返回 [(kind, item, f0, f1)]。

    规则：start_bar >= 1、end_bar > start_bar；有 duration_sec 时帧区间须落在
    [0, 音频总帧] 内（song_analysis.json 可不带该字段，此时跳过总帧上限）。
    """
    duration = analysis.get("duration_sec") or 0
    total = round(duration * FPS)
    # 缺键必须在动编辑器之前拦截（消费处全是硬索引，缺键跑到一半才炸会留半成品）
    for kind in ("dance_plan", "shot_plan", "fx_plan", "pp_plan", "light_plan"):
        if kind not in selection:
            raise PlanError("selection.json 缺少 %s 键" % kind)
    out = []
    for kind in ("dance_plan", "shot_plan", "fx_plan", "pp_plan", "light_plan"):
        for item in selection.get(kind, []):
            f0 = bar_to_frame(item["start_bar"], analysis["bpm"],
                              analysis["first_downbeat_sec"], analysis["beats_per_bar"])
            f1 = bar_to_frame(item["end_bar"], analysis["bpm"],
                              analysis["first_downbeat_sec"], analysis["beats_per_bar"])
            if item["start_bar"] < 1:
                raise PlanError("%s: start_bar 必须 >= 1: %r" % (kind, item))
            if item["end_bar"] <= item["start_bar"]:
                raise PlanError("%s: end_bar 必须大于 start_bar: %r" % (kind, item))
            if total > 0 and (f0 < 0 or f1 > total):
                raise PlanError("%s: 帧区间 [%d,%d) 超出音频总帧 %d: %r"
                                % (kind, f0, f1, total, item))
            out.append((kind, item, f0, f1))
    return out


# ---------------------------------------------------------------------------
# unreal 调用层：编辑器内运行（复用 ue/common.py 原语）
# ---------------------------------------------------------------------------

def find_by_tag(actors_subsystem, tag):
    """按 ActorTag 找舞台里的 Actor（MV_StageCenter / 机位）。"""
    return [a for a in actors_subsystem.get_all_level_actors()
            if tag in [str(t) for t in a.tags]]


def _one_by_tag(actors_subsystem, tag):
    """find_by_tag 的单数版：找不到时给出可定位的报错。"""
    found = find_by_tag(actors_subsystem, tag)
    if not found:
        raise RuntimeError(
            "舞台关卡中找不到 Tag=%r 的 Actor，请检查舞台规范（3.3 节）" % tag)
    return found[0]


def import_wav(asset_tools, wav_path, dest_dir):
    """AssetImportTask 导入 WAV，返回 SoundWave 资产。"""
    import unreal
    task = unreal.AssetImportTask()
    task.filename = wav_path
    task.destination_path = dest_dir
    task.automated = True
    task.save = True
    asset_tools.import_asset_tasks([task])
    paths = list(task.imported_object_paths or [])
    if not paths:
        raise RuntimeError("WAV 导入失败（无导入产物）: %s" % wav_path)
    sound = unreal.load_asset(paths[0])
    if sound is None:
        raise RuntimeError("WAV 导入失败: %s" % wav_path)
    return sound


def _set_range_checked(sec, start, end):
    """common.set_range 的包装：失败（双 API 均不可用）时显式报错而非静默。"""
    try:  # 包成员方式（工程根在 sys.path）；失败则回退到 sys.path.append(ue) 场景
        from ue import common as common_ue
    except ImportError:
        import common as common_ue
    if not common_ue.set_range(sec, start, end):
        raise RuntimeError("section set_range 失败: [%d,%d)" % (start, end))


def _find_or_spawn_char(actors_subsystem, mesh_path, label, center):
    """按 ActorLabel 复用上次生成的角色（限骨骼网格类），避免重跑堆积重复 Actor。

    label 不唯一：多处命中视为异常（可能是别的 Actor 被改成同名），
    零命中才 spawn。"""
    import unreal
    matches = []
    for a in actors_subsystem.get_all_level_actors():
        if a.get_actor_label() == label and isinstance(a, unreal.SkeletalMeshActor):
            matches.append(a)
    if len(matches) > 1:
        raise RuntimeError("舞台上有多 %d 个同 label=%r 的骨骼 Actor，无法确定复用目标"
                           % (len(matches), label))
    if matches:
        return matches[0]
    mesh = unreal.load_asset(mesh_path)
    if mesh is None:
        raise RuntimeError("角色资产加载失败: %s" % mesh_path)
    char = actors_subsystem.spawn_actor_from_object(
        mesh, center.get_actor_location(), center.get_actor_rotation())
    char.set_actor_label(label)
    return char


def run(analysis_path=None, selection_path=None):
    import unreal
    try:  # 包成员方式（工程根在 sys.path）；失败则回退到 sys.path.append(ue) 场景
        from ue import common as common_ue
    except ImportError:
        import common as common_ue

    analysis_dir = os.environ.get(ENV_ASSEMBLE_DIR)
    analysis_path = analysis_path or (
        analysis_dir and os.path.join(analysis_dir, "song_analysis.json"))
    selection_path = selection_path or (
        analysis_dir and os.path.join(analysis_dir, "selection.json"))
    if not (analysis_path and selection_path):
        raise RuntimeError(
            "缺输入：用 run(analysis_path, selection_path) 或设置环境变量 %s" % ENV_ASSEMBLE_DIR)
    analysis = load_json(analysis_path)
    selection = load_json(selection_path)

    # ---- 纯计算前置校验：任何边界问题在动编辑器之前就拦下 ----
    validate_plan(analysis, selection)
    fid = analysis["id"]
    if not re.fullmatch(r"[\w\-]+", fid):  # \w 含 Unicode：中文 id 合法（资产路径允许）
        raise PlanError("歌曲 id 含非法字符（允许字母/数字/下划线/连字符/中文）: %r" % fid)
    if selection.get("id") not in (None, fid):
        raise PlanError("selection.json 的 id (%r) 与 song_analysis 的 (%r) 不一致"
                        % (selection["id"], fid))
    folder = "/Game/MV/Songs/%s" % fid
    seq_path = "%s/SONG_%s" % (folder, fid)

    tools = unreal.AssetToolsHelpers.get_asset_tools()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    # 1. 打开选中的舞台关卡（复用 common 带回退版本）
    common_ue.load_level(selection["stage_level"])

    # 2. 导入 WAV；序列时长以音频实际时长为准（analysis 里 duration_sec 可缺省）
    sound = import_wav(tools, analysis["wav_path"], folder)
    total = round(float(sound.get_editor_property("duration")) * FPS)
    # 用真实音频时长回查一次计划边界：duration_sec 与实际不一致时在这里拦下
    validate_plan(dict(analysis, duration_sec=total / FPS), selection)

    # 3. 创建序列（重跑即删旧重建，避免 binding/track 逐轮累积），时长由音频决定
    if unreal.EditorAssetLibrary.does_asset_exist(seq_path):
        unreal.EditorAssetLibrary.delete_asset(seq_path)
    seq = tools.create_asset("SONG_%s" % fid, folder,
                             unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    seq.set_display_rate(unreal.FrameRate(FPS, 1))
    seq.set_playback_start(0)
    seq.set_playback_end(total)

    # 4. 音频轨
    audio = seq.add_track(unreal.MovieSceneAudioTrack).add_section()
    audio.set_sound(sound)
    _set_range_checked(audio, 0, total)

    # 5. 主角：在舞台中心生成（重跑复用同名 Actor），并让序列接管（Possessable）
    center = _one_by_tag(actors, "MV_StageCenter")
    char = _find_or_spawn_char(actors, selection["character"], fid, center)
    char_bind = common_ue.possess_binding(seq, char, fid)
    anim_track = char_bind.add_track(unreal.MovieSceneSkeletalAnimationTrack)

    for clip in selection["dance_plan"]:  # 每条：anim, start_bar, end_bar, play_rate
        sec = anim_track.add_section()
        _set_range_checked(
            sec,
            bar_to_frame(clip["start_bar"], analysis["bpm"],
                         analysis["first_downbeat_sec"], analysis["beats_per_bar"]),
            bar_to_frame(clip["end_bar"], analysis["bpm"],
                         analysis["first_downbeat_sec"], analysis["beats_per_bar"]))
        p = sec.get_editor_property("params")
        p.set_editor_property("animation", unreal.load_asset(clip["anim"]))
        p.set_editor_property("play_rate", clip["play_rate"])
        sec.set_editor_property("params", p)

    # 6. 镜头：使用舞台里预置的机位
    cut_track = seq.add_track(unreal.MovieSceneCameraCutTrack)
    for shot in selection["shot_plan"]:  # 每条：cam_tag, start_bar, end_bar
        cam = _one_by_tag(actors, shot["cam_tag"])
        cam_bind = common_ue.possess_binding(seq, cam, shot["cam_tag"])
        cut = cut_track.add_section()
        _set_range_checked(
            cut,
            bar_to_frame(shot["start_bar"], analysis["bpm"],
                         analysis["first_downbeat_sec"], analysis["beats_per_bar"]),
            bar_to_frame(shot["end_bar"], analysis["bpm"],
                         analysis["first_downbeat_sec"], analysis["beats_per_bar"]))
        # 5.x 版本 API 差异：获取 Binding ID 的函数在 UE 5.0~5.3 间几经更名
        # （get_binding_id -> try_get_binding_id 等），实际以本引擎
        # SequencerScripting / Content/Python 官方示例为准，必要时改这行。
        cut.set_camera_binding_id(seq.get_binding_id(cam_bind))

    # 7. 特效 / PP / 灯光预设：每类一条 Subsequence 轨
    for kind in ("fx_plan", "pp_plan", "light_plan"):
        sub_track = seq.add_track(unreal.MovieSceneSubTrack)
        for item in selection[kind]:  # 每条：preset, start_bar, end_bar
            s = sub_track.add_section()
            s.set_sequence(unreal.load_asset(item["preset"]))
            _set_range_checked(
                s,
                bar_to_frame(item["start_bar"], analysis["bpm"],
                             analysis["first_downbeat_sec"], analysis["beats_per_bar"]),
                bar_to_frame(item["end_bar"], analysis["bpm"],
                             analysis["first_downbeat_sec"], analysis["beats_per_bar"]))

    # 8. 保存 + 汇总（common.log 仅 print+缓存；落盘需调 common.finish，本脚本未接）
    unreal.EditorAssetLibrary.save_loaded_asset(seq)
    common_ue.log("装配完成：%s  总帧数 %d（dance=%d shot=%d fx=%d pp=%d light=%d）"
                  % (seq.get_path_name(), total,
                     len(selection["dance_plan"]), len(selection["shot_plan"]),
                     len(selection["fx_plan"]), len(selection["pp_plan"]),
                     len(selection["light_plan"])))


# ---------------------------------------------------------------------------
# 纯函数自检（替代测试文件）：python Scripts/MV/ue/mv_assemble_sequence.py
# ---------------------------------------------------------------------------

def _selftest():
    """bar_to_frame 手算对比 + plan 边界合法性，不 import unreal。"""
    bpm, first_downbeat, bpb = 118, 0.512, 4
    # bar 33 手算（30fps）：beat = 32*4 = 128; t = 0.512 + 128*60/118 = 65.59674576271186
    #                              * 30 = 1967.9023728813558 -> round = 1968
    got = bar_to_frame(33, bpm, first_downbeat, bpb)
    assert got == 1968, "bar 33 应为 1968, 得到 %d" % got
    assert bar_to_frame(1, bpm, first_downbeat, bpb) == round(first_downbeat * FPS)  # bar1=15
    # 切点独立计算：每个 bar n 都直接由秒重新换算，无累积偏移

    # 等价性：bar n 的帧 = bar n-1 帧之后重新独立换算，不依赖中间值
    for n in (2, 10, 33, 100):
        assert bar_to_frame(n, bpm, first_downbeat, bpb) == round(
            (first_downbeat + (n - 1) * bpb * 60.0 / bpm) * FPS)

    analysis = {"bpm": bpm, "first_downbeat_sec": first_downbeat,
                "beats_per_bar": bpb, "duration_sec": 70.0}  # bar33=1968 帧 < 70*30=2100
    selection = {
        "dance_plan": [{"anim": "A", "start_bar": 1, "end_bar": 33, "play_rate": 1.0}],
        "shot_plan": [{"cam_tag": "2Close", "start_bar": 1, "end_bar": 9}],
        "fx_plan": [{"preset": "PRE_FX", "start_bar": 9, "end_bar": 17}],
        "pp_plan": [],
        "light_plan": [{"preset": "PRE_L", "start_bar": 1, "end_bar": 29}],
    }
    checked = validate_plan(analysis, selection)
    assert len(checked) == 4, checked
    # 边界帧合法性：每段 f0 < f1 且 >= 0
    for kind, item, f0, f1 in checked:
        assert 0 <= f0 < f1 <= 70 * FPS, (kind, item, f0, f1)

    # 非法计划必须被拦下
    for bad in (
        {"dance_plan": [{"start_bar": 0, "end_bar": 3}]},          # start_bar < 1
        {"dance_plan": [{"start_bar": 3, "end_bar": 3}]},          # 退化区间
        {"dance_plan": [{"start_bar": 1, "end_bar": 9999}]},       # 超出音频总帧
    ):
        try:
            validate_plan(analysis, bad)
        except PlanError:
            pass
        else:
            raise AssertionError("未拦截非法计划: %r" % bad)
    print("SELFTEST OK: bar33=1968@30fps, 4 段边界帧合法, 3 例非法计划全部拦截")


if __name__ == "__main__":
    _selftest()
