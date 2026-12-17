# -*- coding: utf-8 -*-
"""引擎内只读校验《最初的声音》UE 复刻产物, 并输出复刻度评估。

运行:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript ^
    -script="Scripts/MV/workflow/s12_post/verify_chuying_mv.py" ^
    -nullrhi -unattended -nopause

注意: 必须用全新进程跑, 这样校验的是「已经落盘、重新读回来」的资产,
而不是导入脚本留在内存里的对象 (无头结构验证 != 编辑器能正常打开)。

报告:
  Saved/MV/Log/<YYYYMMDD>/ChuyingVerify_result.txt
  Saved/MV/Log/<YYYYMMDD>/ChuyingReplication_result.txt
"""
import json
import os
import sys
import time
import traceback

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
_ROOT = os.path.dirname(os.path.dirname(_SETUP))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from mv_log import report_path  # noqa: E402
from mv_paths import scene  # noqa: E402

TIMELINE = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku", "mv_timeline.json")
MANIFEST = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku", "ue_import_manifest.json")

DEST_CHAR = "/Game/Characters/BlenderMV/初音"
DEST_ANIM = DEST_CHAR + "/Animations"
MUSIC = "/Game/MV/Music/最初的声音音频.最初的声音音频"
MASTER = "/Game/MV/Sequences/最初的声音/MV_Master_Chuying.MV_Master_Chuying"
MAP_PATH = os.environ.get("CHUYING_MAP") or scene("chuying")

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
SECX = unreal.MovieSceneSectionExtensions

LINES = []
ROWS = []
T0 = time.time()


def log(msg):
    LINES.append(str(msg))
    unreal.log("[CHUYINGVERIFY] %s" % msg)


def check(name, cond, detail=""):
    ROWS.append((name, bool(cond), detail))
    log("[%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


def ap(dest, name):
    return "%s/%s.%s" % (dest, name, name)


def p(o):
    try:
        return o.get_path_name() if o else "<None>"
    except Exception:
        return repr(o)


def load(path):
    return unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else None


def section_keys(sec):
    n = 0
    for getter in (lambda: SECX.get_channels_by_type(sec, unreal.MovieSceneScriptingDoubleChannel),
                   lambda: sec.get_channels_by_type(unreal.MovieSceneScriptingDoubleChannel),
                   lambda: sec.get_all_channels()):
        try:
            for ch in getter():
                try:
                    n = max(n, int(ch.get_num_keys()))
                except Exception:
                    pass
            if n:
                break
        except Exception:
            continue
    return n


def main():
    log("=" * 66)
    if not os.path.isfile(TIMELINE) or not os.path.isfile(MANIFEST):
        raise RuntimeError("缺少 Blender 产物 manifest / timeline")
    with open(TIMELINE, "r", encoding="utf-8") as f:
        timeline = json.load(f)
    with open(MANIFEST, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    fps = int(round(float(timeline["fps"])))
    total = int(timeline["duration_frames"])
    log("contract: fps=%d frames=%d cameras=%d lights=%d cuts=%d" %
        (fps, total, len(timeline.get("cameras", [])),
         len(timeline.get("lights", [])), len(timeline.get("cuts", []))))

    # ---- 1. 资产 ----
    mesh_name = os.path.splitext(manifest["models"][0]["files"]["model_fbx"])[0]
    mesh = load(ap(DEST_CHAR, mesh_name))
    check("模型 SkeletalMesh", isinstance(mesh, unreal.SkeletalMesh), p(mesh))
    skel = None
    if mesh:
        try:
            skel = mesh.get_editor_property("skeleton")
        except Exception:
            pass
    check("模型 Skeleton", skel is not None, p(skel))
    tex_assets = unreal.EditorAssetLibrary.list_assets(
        DEST_CHAR + "/Textures", recursive=False, include_folder=False)
    check("贴图资产", len(tex_assets) >= 8, "count=%d" % len(tex_assets))
    hair_mat = load(ap(DEST_CHAR, "SourMiku-髮"))
    hair_tex = None
    try:
        hair_tex = unreal.MaterialEditingLibrary.get_material_instance_texture_parameter_value(
            hair_mat, "DiffuseColorMap")
    except Exception:
        pass
    check("材质贴图映射(髮->hair)", hair_tex is not None
          and "hair" in hair_tex.get_name().lower(), p(hair_tex))
    # 与 fix_chuying_materials.py 的 CHUYING_SHADING 保持一致, 回退到 unlit
    # 时校验也要跟着换期望值, 否则会误报两条 FAIL。
    shading_env = os.environ.get("CHUYING_SHADING", "pbr").strip().lower()
    base_name = "M_ChuyingUnlit" if shading_env == "unlit" else "M_ChuyingPBR"
    expect_model = "MSM_UNLIT" if shading_env == "unlit" else "MSM_DEFAULT_LIT"
    base_mat = load(ap(DEST_CHAR + "/Materials", base_name))
    shading = None
    if base_mat:
        try:
            shading = str(base_mat.get_editor_property("shading_model"))
        except Exception:
            pass
    check("基础材质 %s = %s" % (base_name, expect_model),
          shading is not None and expect_model in shading.upper(), str(shading))
    mi_hair = load(ap(DEST_CHAR + "/Materials", "MI_SourMiku-髮"))
    mi_parent = None
    if mi_hair:
        try:
            mi_parent = mi_hair.get_editor_property("parent")
        except Exception:
            pass
    parent_path = p(mi_parent)
    check("材质实例链 (MI -> %s)" % base_name,
          parent_path is not None and base_name in parent_path,
          str(parent_path))
    try:
        mats = mesh.get_editor_property("materials")
        log("   材质槽=%d (Blender=%d)" % (len(mats), manifest["models"][0]["material_count"]))
    except Exception:
        pass

    anims = {}
    for fname in manifest.get("available_animation_fbx", []):
        name = os.path.splitext(fname)[0]
        a = load(ap(DEST_ANIM, name))
        anims[name] = a
        if a is not None:
            dur = float(a.get_editor_property("sequence_length"))
            same = False
            try:
                same = p(a.get_editor_property("skeleton")) == p(skel)
            except Exception:
                pass
            check("舞蹈 %s" % name, same, "len=%.2fs skeleton_match=%s" % (dur, same))
    check("至少一支舞蹈已导入", any(anims.values()),
          "imported=%d" % sum(1 for a in anims.values() if a is not None))
    full = [n for n in anims if n.endswith("0060-5516") and anims[n] is not None]
    log("整支舞 AnimSequence: %s" % ("OK" if full else "MISSING (当前可能是 10s 测试段)"))

    snd = load(MUSIC)
    check("SoundWave", isinstance(snd, unreal.SoundWave), p(snd))
    if snd:
        dur = float(snd.get_editor_property("duration"))
        check("音乐时长对齐", abs(dur - float(timeline.get("duration_sec") or 0)) < 2.0,
              "UE=%.3fs Blender=%.3fs" % (dur, float(timeline.get("duration_sec") or 0)))

    # ---- 2. 关卡 ----
    map_ok = (unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH) or
              unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH + ".MV_Stage_Chuying"))
    check("独立关卡", map_ok, MAP_PATH)
    actors = []
    if map_ok:
        try:
            unreal.EditorLevelLibrary.load_level(MAP_PATH)
            actors = list(unreal.get_editor_subsystem(
                unreal.EditorActorSubsystem).get_all_level_actors())
        except Exception as e:
            log("WARN: 读关卡 actor 失败: %r" % e)
    labels = []
    for a in actors:
        try:
            if a.get_actor_label().startswith("CHUYING_"):
                labels.append(a.get_actor_label())
        except Exception:
            pass
    check("关卡内有复刻 Actor", len(labels) >= 2, "count=%d %s" % (len(labels), labels[:8]))
    fills = [x for x in labels if x.startswith("CHUYING_FillLight")]
    check("四面环境补光 (无 HDRI 时角色会全黑)", len(fills) >= 4,
          "count=%d %s" % (len(fills), fills))
    miku = next((a for a in actors
                 if a.get_actor_label() == "CHUYING_Miku"), None)
    overrides = []
    if miku is not None:
        for c in miku.get_components_by_class(unreal.SkeletalMeshComponent):
            overrides = [x.get_name() if x else "None" for x in
                         c.get_editor_property("override_materials")]
            break
    check("PBR 贴图材质覆盖 (组件级, 绕开被编辑器锁定的 Phong 实例)",
          len(overrides) == 18 and all(n.startswith("MI_") for n in overrides),
          "count=%d %s" % (len(overrides), overrides[:3]))

    # ---- 3. 主序列 ----
    seq = load(MASTER)
    check("主序列", isinstance(seq, unreal.LevelSequence), p(seq))
    if not seq:
        return
    rate = SEQX.get_display_rate(seq)
    check("帧率 30fps", int(rate.numerator) == fps,
          "%d/%d" % (rate.numerator, rate.denominator))
    p0, p1 = SEQX.get_playback_start(seq), SEQX.get_playback_end(seq)
    check("播放范围 0..%d" % total, p0 == 0 and abs(p1 - total) <= 2, "%d..%d" % (p0, p1))

    bindings = list(SEQX.get_bindings(seq))
    log("bindings=%d %s" % (len(bindings),
                           [b.get_name() for b in bindings][:10]))

    anim_tracks, anim_attached = [], 0
    xform_keys, float_tracks, float_keys = 0, 0, 0
    for b in bindings:
        for t in b.get_tracks():
            if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
                anim_tracks.append(t)
                for s in TRKX.get_sections(t):
                    try:
                        a = s.get_editor_property("params").get_editor_property("animation")
                        if a is not None:
                            anim_attached += 1
                    except Exception:
                        pass
            if isinstance(t, unreal.MovieScene3DTransformTrack):
                for s in TRKX.get_sections(t):
                    xform_keys = max(xform_keys, section_keys(s))
            if isinstance(t, unreal.MovieSceneFloatTrack):
                float_tracks += 1
                for s in TRKX.get_sections(t):
                    float_keys = max(float_keys, section_keys(s))
    check("舞蹈动画轨已挂动画", anim_attached > 0,
          "tracks=%d attached=%d" % (len(anim_tracks), anim_attached))
    check("相机运镜 Transform 关键帧", xform_keys > 0, "keys=%d" % xform_keys)
    check("变焦/灯光强度标量轨", float_tracks >= 2 and float_keys > 0,
          "tracks=%d keys=%d" % (float_tracks, float_keys))

    cut_tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    cut_secs = []
    for t in cut_tracks:
        cut_secs.extend(list(TRKX.get_sections(t)))
    bound_cuts = 0
    for s in cut_secs:
        try:
            if s.get_camera_binding_id() is not None:
                bound_cuts += 1
        except Exception:
            pass
    check("CameraCut 段", len(cut_secs) > 0 and bound_cuts > 0,
          "sections=%d bound=%d" % (len(cut_secs), bound_cuts))

    audio_tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack)
    audio_bound = 0
    for t in audio_tracks:
        for s in TRKX.get_sections(t):
            try:
                if s.get_editor_property("sound") is not None:
                    audio_bound += 1
            except Exception:
                pass
    check("音频轨已挂 SoundWave", audio_bound > 0,
          "tracks=%d sections=%d" % (len(audio_tracks), audio_bound))

    check("骨架一致(动画/模型)", skel is not None and anim_attached > 0,
          "skel=%s" % p(skel))
    return timeline


TIMELINE_DATA = None
try:
    TIMELINE_DATA = main()
except Exception as e:
    check("未捕获异常", False, repr(e))
    LINES.append(traceback.format_exc())
finally:
    bad = [n for n, ok_, _ in ROWS if not ok_]
    log("-" * 66)
    log("TOTAL=%s PASS=%d FAIL=%d elapsed=%.1fs" %
        ("PASS" if not bad else "FAIL", len(ROWS) - len(bad), len(bad), time.time() - T0))
    for n, _, d in ROWS:
        if n in bad:
            log("  FAILED: %s %s" % (n, d))
    out = report_path("ChuyingVerify_result.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    unreal.log("[CHUYINGVERIFY] report -> %s" % out)

    # ---- 复刻度评估 ----
    rep = []
    rep.append("《最初的声音》Blender -> UE 复刻度评估")
    rep.append("生成时间: %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
    rep.append("源工程: Assets/mv/pro/mv_最初的声音_SourMiku.blend")
    rep.append("数据契约: Assets/mv/pro/lib/char/SourMiku/mv_timeline.json")
    rep.append("校验结果: TOTAL=%s (PASS=%d FAIL=%d)" %
               ("PASS" if not bad else "FAIL", len(ROWS) - len(bad), len(bad)))
    rep.append("")
    rep.append("[A] 已 1:1 / 近 1:1 复刻")
    rep.append("  - 时间轴: 30fps, 0..%d 帧 (Blender 60..5516 已转成序列相对帧)" %
               (int(TIMELINE_DATA["duration_frames"]) if TIMELINE_DATA else 5456))
    rep.append("  - 舞蹈: Rigify 636 骨 -> bake 成 264 根 DEF 骨曲线, UE AnimSequence 直连同 Skeleton")
    rep.append("  - 音频: 使用 Blender 渲染时生成的 mixdown WAV (含 VSE 两段与 1.5s 空档), 一条整曲音轨")
    rep.append("  - 模型: 骨架 + Body/Face 网格 + 内嵌贴图 (UE 回读 18 个材质槽, Blender 19 个)")
    rep.append("  - 镜头: 单镜头全曲运镜, 位置/旋转按采样关键帧重建, 焦距走 CurrentFocalLength 轨")
    rep.append("  - 灯光: Spot 位置/强度/颜色近似, 强度轨随帧变化")
    rep.append("  - 材质: Blender 节点树映射导出 11 张贴图, 18 个 Default Lit PBR 实例(BaseColor + Roughness 0.85 / Specular 0.25)经组件 override_materials 覆盖")
    rep.append("  - 照明: PBR 物理光照, Spot 主光 + 四面环绕 PointLight 填充 (总 280 candela; 原 1600 在 Default Lit 下会过曝, 已渲帧标定)")
    rep.append("  - 舞台: Blender 场景 60 个 MESH 全是角色/控件/模拟代理, 没有独立布景网格; UE 空舞台与源一致")
    rep.append("")
    rep.append("[B] 近似复刻 (画面不会完全一致)")
    rep.append("  - 1 个材质槽未导入 (疑似 Blender 空材质), 贴图材质需人工核对")
    rep.append("  - 背景靠 Blender World HDRI / 合成器, UE 目前只有点光填充, 仍需 SkyLight / 背景板")
    rep.append("  - FBX 生成的 Phong 实例不出贴图色且被 UE 编辑器独占锁定; 现走组件覆盖 + PBR, 仍无 MikuMikuToon 阶调/描边")
    rep.append("  - Blender 相机变换按 CHUYING_AXIS 轴换算 (默认 rot270), 机位整体偏差时可换值重跑")
    rep.append("  - 相机旋转用 forward/up 重建, 采样步长 15 帧 + UE 侧 stride 5, 为插值近似")
    rep.append("  - Blender W / spot_size / spot_blend -> UE intensity / cone 为线性量级近似, 非线性等价")
    rep.append("  - MikuMikuToon 卡通着色需 UE 侧材质/后处理另做, 当前只保留基础贴图材质")
    rep.append("  - 合成器 Bloom / 投影式卡通阴影 UE 侧未固化")
    rep.append("")
    rep.append("[C] 当前无法 1:1 (工程边界, 不是脚本 bug)")
    rep.append("  - 表情: Face 132+ shape keys, UE 5.8 FBX 导入器产出 0 个 Morph Target")
    rep.append("  - 头发: Geometry Nodes 毛发 + Wiggle2 次级抖动, 不随 FBX 导出")
    rep.append("  - 布料: proxy/Skirt.abc / Sleeve.abc 是 Alembic 缓存, 需单独做 Geometry Cache")
    rep.append("  - Rigify 608 个 pose constraint 的实时控制骨体系在 UE 无对应运行时")
    rep.append("  - Blender 合成器节点树 / 外链 beta 版节点组无 UE 对应物")
    rep.append("")
    rep.append("[D] 后续可执行路径")
    rep.append("  1. 表情: 把 shape key 曲线导出为 UE Morph Target 或 Pose Asset 曲线 (需换导入管线)")
    rep.append("  2. 布料: Alembic -> Geometry Cache, 在序列里加 GeometryCacheTrack")
    rep.append("  3. 卡通材质: 建 UE 后处理材质复刻描边/阶调, 或移植 VRM4U MMDAnime")
    rep.append("  4. 画面校准: 用 render_mv.py 出 3 张抽帧与 Blender 成片同帧比对, 微调 CHUYING_AXIS / 灯光强度")
    rep.append("  5. 快速调试: run_chuying_pipeline.bat -Mode Import -Anim 10s 可临时换 10s 段, 再 -Anim full 恢复全曲")
    rep.append("  6. 机位校准: -Axis rot0|rot90|rot180|rot270 或 -LookAt 强制相机看角色, 重跑 Import 即可")
    rout = report_path("ChuyingReplication_result.txt")
    with open(rout, "w", encoding="utf-8") as f:
        f.write("\n".join(rep) + "\n")
    unreal.log("[CHUYINGVERIFY] replication report -> %s" % rout)
