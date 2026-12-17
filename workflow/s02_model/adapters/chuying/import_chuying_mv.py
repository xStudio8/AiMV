# -*- coding: utf-8 -*-
"""一键把 Blender《最初的声音》MV 导入 UE 并搭好复刻主序列。

消费三个 Blender 产物 (Assets/mv/pro/lib/char/SourMiku/):
  ue_import_manifest.json      模型 / 舞蹈 FBX / 骨架与帧范围
  mv_timeline.json             相机 / 灯光 / 镜头切换 / 音频时间轴
  material_texture_map.json    材质名 -> 颜色贴图 (修 FBX 材质全指向 skin-edit)

落盘 UE 资产:
  模型+Skeleton+材质   /Game/Characters/BlenderMV/初音/
  舞蹈 AnimSequence    /Game/Characters/BlenderMV/初音/Animations/
  SoundWave            /Game/MV/Music/最初的声音音频
  关卡                 /Game/MV/Maps/MV_Stage_Chuying
  主序列               /Game/MV/Sequences/最初的声音/MV_Master_Chuying

运行 (先关闭 GUI 编辑器):
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript ^
    -script="Scripts/MV/workflow/s02_model/adapters/chuying/import_chuying_mv.py" ^
    -nullrhi -unattended -nopause

环境变量:
  CHUYING_ANIM=full|10s|skip   舞蹈 FBX (默认 full=整支舞 5457 帧)
  CHUYING_AXIS=flipy|rot270|rot0|rot90|rot180  Blender→UE 水平轴换算
                                  (默认 flipy: 必须与 FBX 导入实际映射一致,
                                   实测角色骨骼空间 = Blender (x,-y,z);
                                   用 rot270 会让相机瞄准点与角色差 60°,
                                   表现为「角色出画 = 黑帧」)
  CHUYING_KEY_STRIDE=N         相机/灯光关键帧二次降采样步长 (默认 5)
  CHUYING_LOOKAT=1             强制所有相机看向角色 (默认 0=忠实复刻 Blender 朝向)
  CHUYING_AUX=1                连恒在原点的 Blender 辅助相机/灯一起建 (默认 0=跳过)
  CHUYING_FORCE=1              强制清空主序列轨道重建
  CHUYING_MAP                 覆盖关卡路径
  CHUYING_DRY=1                只打印计划不落盘

  角色走位: Blender 里角色随舞移动, UE 侧 root motion/骨平移不生效;
  export_chuying_timeline.py 逐帧采样 DEF-Pelvis 相对 bind 的位移
  (mv_timeline.json 的 character.path), 本脚本建成角色 transform 轨
  (与相机同模式), 身体旋转仍由动画负责。

已知边界 (见报告, 不假装能 1:1):
  * UE 5.8 FBX 导入器不产 Morph Target → 脸部表情无法复刻
  * MikuMikuToon 卡通材质 / 合成器 Bloom / 投影阴影需 UE 侧另做
  * Geometry Nodes 头发 / Wiggle2 / Alembic 裙袖布料不随 FBX 走
  * 镜头是采样+插值近似, 灯光参数只做线性近似
  * 不要写 InterchangeGenericMeshPipeline 的 CDO (会触发 EXIT=3 断言)

报告: Saved/MV/Log/<YYYYMMDD>/ChuyingImport_result.txt
"""
import json
import os
import sys
import time
import traceback

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_ROOT = os.path.dirname(_SETUP)
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from mv_log import report_path  # noqa: E402
from mv_paths import scene  # noqa: E402

SRC_DIR = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku")
MANIFEST = os.path.join(SRC_DIR, "ue_import_manifest.json")
TIMELINE = os.path.join(SRC_DIR, "mv_timeline.json")
MAT_MAP = os.path.join(SRC_DIR, "material_texture_map.json")
TEXTURE_DIR = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku", "textures")
WAV_MIXDOWN = os.path.join(_ROOT, "Assets", "mv", "pro", "render", "最初的声音_audio.wav")
WAV_SOURCE = os.path.join(_ROOT, "Assets", "mv", "music", "pv_810.wav")

DEST_CHAR = "/Game/Characters/BlenderMV/初音"
# 捏脸版资产 (含 Morph Target) —— 由 chuying/fix_chuying_morph.py 产出。
# 覆写旧资产会静默丢 morph, 故 morph 版是独立资产名; 本脚本必须优先用它,
# 否则重跑会把角色/序列指回无 morph 的旧资产, 抹掉 C3 成果。
MORPH_DIR = DEST_CHAR + "/Morph"
MORPH_MESH = MORPH_DIR + "/SourMiku_Model_Morph"
MORPH_ANIM = MORPH_DIR + "/Animations/SourMiku_Dance_0060-5516_Morph"
DEST_ANIM = DEST_CHAR + "/Animations"
DEST_TEX = DEST_CHAR + "/Textures"
# 四面补光总强度(UE candela)。1600 是 Phong/Unlit 时代的经验值, 换成
# Default Lit PBR 后会把角色压成一片死白(命令行渲帧实测), 280 为 PBR 标定值。
# 2026-11-06 标定: 4x8=32 实测与 Blender 源亮度匹配 (原 400/280 导致角色过曝纯白)
FILL_INTENSITY = 32.0
DEST_MUSIC = "/Game/MV/Music"
MUSIC_NAME = "最初的声音音频"
DEST_SEQ_DIR = "/Game/MV/Sequences/最初的声音"
MASTER_SEQ = DEST_SEQ_DIR + "/MV_Master_Chuying"
DEFAULT_MAP = scene("chuying")
LEVEL_LABEL_PREFIX = "CHUYING_"

ANIM_MODE = os.environ.get("CHUYING_ANIM", "full").lower()
AXIS_MODE = os.environ.get("CHUYING_AXIS", "flipy").lower()
KEY_STRIDE = max(1, int(os.environ.get("CHUYING_KEY_STRIDE", "5")))
FORCE = os.environ.get("CHUYING_FORCE") == "1"
DRY = os.environ.get("CHUYING_DRY") == "1"
LOOKAT = os.environ.get("CHUYING_LOOKAT") == "1"
KEEP_AUX = os.environ.get("CHUYING_AUX") == "1"
MAP_PATH = os.environ.get("CHUYING_MAP") or DEFAULT_MAP
UNIT = 100.0

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
SECX = unreal.MovieSceneSectionExtensions

LINES = []
FAILS = []
T0 = time.time()


def log(msg):
    LINES.append(str(msg))
    unreal.log("[CHUYING] %s" % msg)


def fail(msg):
    FAILS.append(msg)
    log("FAIL: %s" % msg)


def ok(msg):
    log("OK: %s" % msg)


def is_aux_object(spec):
    """Blender 里给约束当目标的辅助相机/灯: 全程停在原点、没有运镜。

    这类对象不是实际渲染设备, 在 UE 里建出来只会在角色脚下多一盏灯/一台相机。
    """
    if KEEP_AUX:
        return False
    keys = spec.get("keys") or []
    if not keys:
        return True
    return all(all(abs(float(x)) < 1e-5 for x in (k.get("loc") or [0, 0, 0]))
               for k in keys)


def asset_path(dest, name):
    return "%s/%s.%s" % (dest, name, name)


def path_of(o):
    try:
        return o.get_path_name() if o else "<None>"
    except Exception:
        return repr(o)


def set_if(obj, name, value):
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception:
        return False


def enum_value(cls, keyword):
    name = next((n for n in dir(cls) if keyword.upper() in n.upper()), None)
    return getattr(cls, name) if name else None


# ---------------- Blender -> UE 坐标 ----------------

def _rot_xy(x, y, mode):
    if mode == "rot0":
        return x, y
    if mode == "rot90":
        return -y, x
    if mode == "rot180":
        return -x, -y
    if mode == "flipy":
        return x, -y
    return y, -x          # rot270


def to_ue(v, scale=UNIT):
    x, y = _rot_xy(float(v[0]), float(v[1]), AXIS_MODE)
    return [x * scale, y * scale, float(v[2]) * scale]


def to_ue_vector(v, scale=UNIT):
    return unreal.Vector(*to_ue(v, scale))


def direction_ue(v):
    return unreal.Vector(*to_ue(v, 1.0))


def actor_rotation(loc, fwd, up):
    """用 Blender 求值后的 forward/up 重建 UE 相机旋转 (含 roll)。"""
    try:
        return unreal.MathLibrary.make_rot_from_xz(direction_ue(fwd), direction_ue(up))
    except Exception:
        return unreal.MathLibrary.find_look_at_rotation(
            loc, loc + direction_ue(fwd) * 1000.0)


def key_forward(key, char_root):
    """CHUYING_LOOKAT=1 时把视线改成指向角色胸口, 保证画面里有人。"""
    if not LOOKAT:
        return key.get("forward") or [0, 1, 0]
    loc = key.get("loc") or [0, 0, 0]
    tgt = [float(char_root[0]), float(char_root[1]),
           float(char_root[2]) + 1.0]
    v = [tgt[i] - float(loc[i]) for i in range(3)]
    n = (sum(x * x for x in v)) ** 0.5
    return [x / n for x in v] if n > 1e-6 else [0, 1, 0]


# ---------------- FBX / WAV 导入 ----------------

def make_task(filename, dest, name, options=None):
    t = unreal.AssetImportTask()
    t.filename = filename
    t.destination_path = dest
    t.destination_name = name
    t.automated = True
    t.replace_existing = True
    t.save = True
    if options is not None:
        t.options = options
    return t


def mesh_options():
    o = unreal.FbxImportUI()
    for k, v in (("import_mesh", True), ("import_as_skeletal", True),
                 ("import_animations", False), ("import_materials", True),
                 ("import_textures", True),
                 ("automated_import_should_detect_type", False)):
        set_if(o, k, v)
    mt = enum_value(unreal.FBXImportType, "SKELETAL")
    if mt is not None:
        set_if(o, "mesh_type_to_import", mt)
    return o


def anim_options(skeleton):
    o = unreal.FbxImportUI()
    for k, v in (("import_mesh", False), ("import_animations", True),
                 ("import_materials", False), ("import_textures", False),
                 ("automated_import_should_detect_type", False)):
        set_if(o, k, v)
    mt = enum_value(unreal.FBXImportType, "ANIM")
    if mt is not None:
        set_if(o, "mesh_type_to_import", mt)
    if skeleton is not None:
        set_if(o, "skeleton", skeleton)
    return o


def run_task(task, label):
    log("import[%s] %s -> %s/%s" % (label, os.path.basename(task.filename),
                                    task.destination_path, task.destination_name))
    try:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        unreal.SystemLibrary.collect_garbage()
    except Exception as e:
        fail("%s 导入异常: %r" % (label, e))
        return None
    obj = unreal.load_asset(asset_path(task.destination_path, task.destination_name))
    if obj is None:
        fail("%s 导入后资产不存在" % label)
    else:
        ok("%s -> %s" % (label, path_of(obj)))
    return obj


def import_model(manifest):
    name = os.path.splitext(manifest["models"][0]["files"]["model_fbx"])[0]
    src = os.path.join(SRC_DIR, manifest["models"][0]["files"]["model_fbx"])
    dest_path = asset_path(DEST_CHAR, name)
    if unreal.EditorAssetLibrary.does_asset_exist(dest_path):
        mesh = unreal.load_asset(dest_path)
        log("model exists, reuse: %s" % path_of(mesh))
    else:
        if not os.path.isfile(src):
            fail("模型 FBX 不存在: %s" % src)
            return None, None
        unreal.EditorAssetLibrary.make_directory(DEST_CHAR)
        mesh = run_task(make_task(src, DEST_CHAR, name, mesh_options()), "model")
    if mesh is None:
        return None, None
    morph = unreal.load_asset(MORPH_MESH)
    if morph is not None:
        try:
            n_morph = len(morph.get_editor_property("morph_targets"))
        except Exception:
            n_morph = 0
        if n_morph > 0:
            mesh = morph
            log("use morph mesh: %s (morph=%d)" % (path_of(mesh), n_morph))
    skel = None
    for prop in ("skeleton", "skeleton_asset"):
        try:
            skel = mesh.get_editor_property(prop)
            if skel:
                break
        except Exception:
            pass
    log("mesh=%s skeleton=%s" % (path_of(mesh), path_of(skel)))
    if skel is None:
        fail("模型没有 Skeleton, 动画无法导入")
    return mesh, skel


def pick_anim_fbx(manifest):
    files = manifest.get("available_animation_fbx") or []
    if ANIM_MODE == "10s":
        want = [f for f in files if f.endswith("_0060-0359.fbx")]
    else:
        want = [f for f in files if f.endswith("_0060-5516.fbx")]
    if not want:
        want = [manifest["models"][0]["files"].get("animation_fbx")]
    return want[0] if want and want[0] else None


def import_animation(manifest, skel):
    if ANIM_MODE == "skip":
        log("CHUYING_ANIM=skip, 跳过舞蹈导入")
        return None
    fname = pick_anim_fbx(manifest)
    if not fname:
        fail("manifest 里没有可用的舞蹈 FBX")
        return None
    src = os.path.join(SRC_DIR, fname)
    name = os.path.splitext(fname)[0]
    dest_path = asset_path(DEST_ANIM, name)
    # 骨架是 morph 版骨架 -> 必须用绑同一骨架的 morph 动画
    if skel is not None and "Morph" in str(path_of(skel)):
        morph_anim = unreal.load_asset(MORPH_ANIM)
        if morph_anim is not None:
            log("use morph anim: %s" % path_of(morph_anim))
            return morph_anim
    if unreal.EditorAssetLibrary.does_asset_exist(dest_path):
        anim = unreal.load_asset(dest_path)
        try:
            a_skel = anim.get_editor_property("skeleton")
        except Exception:
            a_skel = None
        if skel is None or a_skel is None or a_skel == skel:
            log("dance exists, reuse: %s" % path_of(anim))
            return anim
        log("dance exists but bound to another skeleton, re-import")
    if not os.path.isfile(src):
        fail("舞蹈 FBX 不存在: %s" % src)
        return None
    if skel is None:
        fail("没有 Skeleton, 跳过舞蹈导入")
        return None
    unreal.EditorAssetLibrary.make_directory(DEST_ANIM)
    return run_task(make_task(src, DEST_ANIM, name, anim_options(skel)), "dance")


def import_music(timeline):
    wav = (timeline.get("audio") or {}).get("preferred_wav") or WAV_MIXDOWN
    if not os.path.isfile(wav):
        wav = WAV_SOURCE
    if not os.path.isfile(wav):
        fail("音频文件不存在: %s / %s" % (WAV_MIXDOWN, WAV_SOURCE))
        return None
    dest_path = asset_path(DEST_MUSIC, MUSIC_NAME)
    if unreal.EditorAssetLibrary.does_asset_exist(dest_path):
        snd = unreal.load_asset(dest_path)
        log("music exists, reuse: %s" % path_of(snd))
        return snd
    unreal.EditorAssetLibrary.make_directory(DEST_MUSIC)
    snd = run_task(make_task(wav, DEST_MUSIC, MUSIC_NAME), "music")
    if snd is not None and not isinstance(snd, unreal.SoundWave):
        log("WARN: 音乐资产类型为 %s (非 SoundWave), 音频轨可能挂不上" %
            snd.get_class().get_name())
    return snd


def sanitize_asset_name(filename):
    stem = os.path.splitext(filename)[0]
    return "".join(ch if (ch.isalnum() or ch in "_-") else "_"
                   for ch in stem).strip("_") or "Texture"


def ensure_materials():
    """FBX 导入器把 18 个材质实例全指向 skin-edit, 角色会变粉白剪影。

    按 export_chuying_materials.py 导出的 Blender 映射, 导入贴图并把
    DiffuseColorMap 重连到各自真正的颜色贴图 (跳过 normal/height)。
    """
    if not os.path.isfile(MAT_MAP):
        log("WARN: 缺 material_texture_map.json, 跳过材质贴图修正")
        return 0
    with open(MAT_MAP, "r", encoding="utf-8") as f:
        m = json.load(f)
    unreal.EditorAssetLibrary.make_directory(DEST_TEX)
    tex = {}
    for fn in m.get("texture_files", []):
        src = os.path.join(TEXTURE_DIR, fn)
        if not os.path.isfile(src):
            log("WARN: 贴图源文件不存在: %s" % src)
            continue
        name = sanitize_asset_name(fn)
        path = asset_path(DEST_TEX, name)
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            obj = unreal.load_asset(path)
        else:
            obj = run_task(make_task(src, DEST_TEX, name), "texture:" + name)
        if obj is not None:
            tex[fn] = obj
    log("textures in UE: %d" % len(tex))
    fixed = 0
    for mi in m.get("materials", []):
        imgs = mi.get("images") or []
        color = [x for x in imgs if not any(
            k in x.lower() for k in ("normal", "height"))] or imgs
        t = tex.get(color[0]) if color else None
        if t is None:
            continue
        mi_path = asset_path(DEST_CHAR, mi["name"])
        inst = unreal.load_asset(mi_path)
        if not isinstance(inst, unreal.MaterialInstanceConstant):
            continue
        try:
            done = unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
                inst, "DiffuseColorMap", t)
            # 规范化 FBX Phong 参数, 保证重跑流水线后材质状态确定
            try:
                unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(
                    inst, "AmbientColor", unreal.LinearColor(0.0, 0.0, 0.0, 1.0))
            except Exception:
                pass
            unreal.EditorAssetLibrary.save_asset(mi_path, only_if_is_dirty=False)
            if done:
                fixed += 1
        except Exception as e:
            log("WARN: %s 贴图绑定失败: %r" % (mi["name"], e))
    ok("materials fixed: %d/%d (DiffuseColorMap)" % (
        fixed, len(m.get("materials", []))))
    return fixed


# ---------------- 关卡 / Actor ----------------

def get_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def ensure_map():
    if unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH):
        log("map exists, load: %s" % MAP_PATH)
        return unreal.EditorLevelLibrary.load_level(MAP_PATH)
    log("create new empty level: %s" % MAP_PATH)
    try:
        r = unreal.EditorLevelLibrary.new_level(MAP_PATH)
        log("new_level -> %s" % r)
    except Exception as e:
        log("WARN: new_level 失败: %r" % e)
        try:
            r = unreal.EditorLoadingAndSavingUtils.new_blank_map(MAP_PATH)
            log("new_blank_map -> %s" % r)
        except Exception as e2:
            log("WARN: new_blank_map 失败: %r" % e2)
    if unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH):
        ok("map created: %s" % MAP_PATH)
        return unreal.EditorLevelLibrary.load_level(MAP_PATH)
    log("WARN: 未能创建独立关卡, 退回当前编辑器世界 (actor 会落在当前地图)")
    return None


def find_actor(label):
    world = get_world()
    if world is None:
        return None
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        try:
            if a.get_actor_label() == label:
                return a
        except Exception:
            pass
    return None


def spawn(cls, label, loc, rot=None):
    a = find_actor(label)
    if a is not None:
        try:
            a.set_actor_location(loc, False, False)
            if rot is not None:
                a.set_actor_rotation(rot, False)
        except Exception:
            pass
        return a
    try:
        a = unreal.EditorLevelLibrary.spawn_actor_from_class(
            cls, loc, rot or unreal.Rotator())
    except Exception as e:
        fail("spawn 失败 %s: %r" % (label, e))
        return None
    if a is None:
        fail("spawn 失败: %s" % label)
        return None
    a.set_actor_label(label)
    return a


def ensure_environment():
    """空关卡没有与 Blender World HDRI 对应的环境光, 实测角色会全黑。

    相机全曲绕角色运动 (frame 900 在 -X 侧), 单侧补光在其它机位会变成
    背光、只剩高光白边。所以四面各放一盏柔和 PointLight 模拟环境填充。
    强度与方位经命令行渲染逐帧验证。
    """
    specs = (
        ("CHUYING_FillLight", (-250.0, 0.0, 200.0)),
        ("CHUYING_FillLight_PX", (250.0, 0.0, 200.0)),
        ("CHUYING_FillLight_NY", (0.0, -250.0, 200.0)),
        ("CHUYING_FillLight_PY", (0.0, 250.0, 200.0)),
    )
    per = FILL_INTENSITY / len(specs)
    made = 0
    for label, xyz in specs:
        a = spawn(unreal.PointLight, label, unreal.Vector(*xyz))
        if a is None:
            continue
        for c in a.get_components_by_class(unreal.LightComponent):
            set_if(c, "intensity", per)
            set_if(c, "attenuation_radius", 2000.0)
            try:
                c.set_editor_property("light_color", unreal.Color(255, 255, 255, 255))
            except Exception:
                pass
            break
        made += 1
    ok("environment fill lights %d/%d intensity=%.0f each (total %.0f)" %
       (made, len(specs), per, FILL_INTENSITY))
    return made == len(specs)


def ensure_character(mesh, timeline):
    char = (timeline.get("character") or {}).get("root") or [0.0, 0.0, 0.0]
    loc = to_ue_vector(char)
    label = LEVEL_LABEL_PREFIX + "Miku"
    a = spawn(unreal.SkeletalMeshActor, label, loc)
    if a is None:
        return None
    comp = a.get_editor_property("skeletal_mesh_component")
    for prop in ("skeletal_mesh_asset", "skeletal_mesh"):
        try:
            comp.set_editor_property(prop, mesh)
            if comp.get_editor_property(prop) is not None:
                break
        except Exception:
            continue
    ok("actor %s loc=%s mesh=%s" % (label, loc, path_of(mesh)))
    return a


def ensure_cameras(timeline, char_root):
    out = {}
    for c in timeline.get("cameras", []):
        if c.get("hide_render"):
            log("skip hidden camera: %s" % c["name"])
            continue
        if is_aux_object(c):
            log("skip Blender 约束辅助相机 (恒在原点): %s" % c["name"])
            continue
        keys = c.get("keys") or []
        k0 = keys[0] if keys else {}
        loc = to_ue_vector(k0.get("loc") or [0, 0, 0])
        rot = actor_rotation(loc, key_forward(k0, char_root),
                             k0.get("up") or [0, 0, 1])
        label = LEVEL_LABEL_PREFIX + "Cam_" + c["name"]
        a = spawn(unreal.CineCameraActor, label, loc, rot)
        if a is None:
            continue
        comp = a.get_cine_camera_component()
        lens = float(k0.get("lens_mm") or c.get("lens_mm") or 35.0)
        for prop in ("current_focal_length", "focal_length"):
            if set_if(comp, prop, lens):
                break
        try:
            fb = comp.get_editor_property("filmback")
            set_if(fb, "sensor_width", float(c.get("sensor_width") or 36.0))
            comp.set_editor_property("filmback", fb)
        except Exception:
            pass
        out[c["name"]] = {"actor": a, "label": label, "spec": c}
        ok("camera %s lens=%.1fmm loc=%s" % (label, lens, loc))
    return out


def ensure_lights(timeline, char_root):
    out = {}
    for l in timeline.get("lights", []):
        if is_aux_object(l):
            log("skip Blender 约束辅助灯 (恒在原点): %s" % l["name"])
            continue
        keys = l.get("keys") or []
        k0 = keys[0] if keys else {}
        loc = to_ue_vector(k0.get("loc") or [0, 0, 0])
        fwd = key_forward(k0, char_root) if LOOKAT else (k0.get("forward") or [0, 0, -1])
        target = loc + direction_ue(fwd) * 500.0
        rot = unreal.MathLibrary.find_look_at_rotation(loc, target)
        label = LEVEL_LABEL_PREFIX + "Light_" + l["name"]
        cls = unreal.SpotLight if l.get("blender_type") == "SPOT" else unreal.PointLight
        a = spawn(cls, label, loc, rot)
        if a is None:
            continue
        energy = float(k0.get("energy") or l.get("energy") or 1000.0)
        color = k0.get("color") or l.get("color") or [1, 1, 1]
        for c in a.get_components_by_class(unreal.LightComponent):
            # Blender W -> UE candela 标定系数 1.7 (2026-11-06 实测: 30W 聚光灯 30*1.7=51
            # 时与 Blender EEVEE 亮度匹配; 原 *20 导致 600 过曝纯白)
            set_if(c, "intensity", max(1.0, energy * 1.7))
            try:
                c.set_editor_property("light_color", unreal.Color(
                    int(max(0.0, min(1.0, color[0])) * 255),
                    int(max(0.0, min(1.0, color[1])) * 255),
                    int(max(0.0, min(1.0, color[2])) * 255), 255))
            except Exception:
                pass
            if l.get("blender_type") == "SPOT" and l.get("spot_size_deg"):
                set_if(c, "outer_cone_angle", float(l["spot_size_deg"]) * 0.5)
                set_if(c, "inner_cone_angle", float(l["spot_size_deg"]) * 0.5 *
                       (1.0 - float(l.get("spot_blend") or 0.15)))
            set_if(c, "attenuation_radius", 5000.0)
            break
        out[l["name"]] = {"actor": a, "label": label, "spec": l}
        ok("light %s energy=%.1f loc=%s" % (label, energy, loc))
    return out


# ---------------- Sequencer ----------------

def set_range(sec, start, end):
    try:
        SECX.set_range(sec, int(start), int(end))
        return True
    except Exception:
        try:
            sec.set_start_frame(int(start))
            sec.set_end_frame(int(end))
            return True
        except Exception:
            return False


def clear_sections(track):
    try:
        for s in list(TRKX.get_sections(track)):
            try:
                TRKX.remove_section(track, s)
            except Exception:
                pass
    except Exception:
        pass


def add_section(track):
    for fn in (lambda: TRKX.add_section(track), lambda: track.add_section()):
        try:
            s = fn()
            if s:
                return s
        except Exception:
            continue
    return None


def ensure_master(fps, total):
    if unreal.EditorAssetLibrary.does_asset_exist(MASTER_SEQ):
        seq = unreal.load_asset(MASTER_SEQ)
        log("master exists, reuse: %s" % path_of(seq))
    else:
        unreal.EditorAssetLibrary.make_directory(DEST_SEQ_DIR)
        seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "MV_Master_Chuying", DEST_SEQ_DIR,
            unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
        log("master created: %s" % path_of(seq))
    if seq is None:
        raise RuntimeError("cannot create master sequence")
    SEQX.set_display_rate(seq, unreal.FrameRate(int(fps), 1))
    SEQX.set_playback_start(seq, 0)
    SEQX.set_playback_end(seq, int(total))
    log("master playback 0..%d @%dfps" % (total, fps))
    return seq


def binding_for(seq, actor, label):
    for b in SEQX.get_bindings(seq):
        try:
            if b.get_name() == label:
                return b
        except Exception:
            pass
    b = SEQX.add_possessable(seq, actor)
    try:
        b.set_name(label)
    except Exception:
        pass
    if b is None:
        raise RuntimeError("cannot possess %s" % label)
    return b


def rebuild_transform(binding, keys, total, label, char_root=None, with_rotation=True):
    """按时间轴 keys 重建 3DTransformTrack (前 3 通道位置, 后 3 通道旋转)。"""
    if not keys:
        return 0
    tracks = [t for t in binding.get_tracks()
              if isinstance(t, unreal.MovieScene3DTransformTrack)]
    track = tracks[0] if tracks else binding.add_track(unreal.MovieScene3DTransformTrack)
    clear_sections(track)
    sec = add_section(track)
    if sec is None:
        fail("%s: 无法创建 Transform section" % label)
        return 0
    set_range(sec, 0, total)
    chans = None
    for getter in (lambda: sec.get_channels_by_type(unreal.MovieSceneScriptingDoubleChannel),
                   lambda: sec.get_all_channels(), lambda: sec.get_channels()):
        try:
            ch = list(getter())
            if len(ch) >= 6:
                chans = ch
                break
        except Exception:
            continue
    if chans is None:
        fail("%s: Transform section 通道不可用" % label)
        return 0
    sampled = keys[::KEY_STRIDE]
    if sampled[-1] is not keys[-1]:
        sampled.append(keys[-1])
    n = 0
    for k in sampled:
        f = unreal.FrameNumber(int(k["frame"]))
        loc = to_ue(k.get("loc") or [0, 0, 0])
        try:
            for i in range(3):
                chans[i].add_key(f, float(loc[i]))
            if with_rotation and len(chans) >= 6:
                rot = actor_rotation(unreal.Vector(*loc),
                                     key_forward(k, char_root or [0, 0, 0]),
                                     k.get("up") or [0, 0, 1])
                for i, val in enumerate((rot.roll, rot.pitch, rot.yaw)):
                    chans[3 + i].add_key(f, float(val))
            n += 1
        except Exception as e:
            log("WARN: %s frame %s key 失败: %r" % (label, k.get("frame"), e))
            break
    log("transform[%s] keys=%d/%d channels=%d" % (label, n, len(sampled), len(chans)))
    return n


def rebuild_float_track(binding, keys, total, label, prop, path, value_key, mul=1.0):
    """灯光强度/相机焦距这类标量轨; API 不可用时降级为静态值, 不算失败。"""
    if not keys:
        return 0
    tracks = [t for t in binding.get_tracks()
              if isinstance(t, unreal.MovieSceneFloatTrack)]
    track = tracks[0] if tracks else binding.add_track(unreal.MovieSceneFloatTrack)
    try:
        unreal.MovieScenePropertyTrackExtensions.set_property_name_and_path(track, prop, path)
    except Exception as e:
        log("WARN: %s FloatTrack 属性绑定不可用, 降级静态值 (%r)" % (label, e))
        return 0
    clear_sections(track)
    sec = add_section(track)
    if sec is None:
        return 0
    set_range(sec, 0, total)
    try:
        chans = list(SECX.get_channels_by_type(sec, unreal.MovieSceneScriptingFloatChannel))
    except Exception:
        try:
            chans = list(sec.get_channels())
        except Exception:
            return 0
    if not chans:
        return 0
    n = 0
    for k in keys[::KEY_STRIDE]:
        try:
            chans[0].add_key(unreal.FrameNumber(int(k["frame"])),
                             float(k.get(value_key) or 0.0) * mul)
            n += 1
        except Exception:
            break
    log("float[%s/%s] keys=%d" % (label, prop, n))
    return n


def rebuild_animation(binding, anim, fps, total, label):
    if anim is None:
        log("WARN: 无舞蹈 AnimSequence, 跳过动画轨")
        return False
    for t in list(binding.get_tracks()):
        if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
            binding.remove_track(t)
        elif isinstance(t, unreal.MovieScene3DTransformTrack):
            # 角色位移由动画骨轨携带; 残留的 Transform 轨会二次位移角色
            binding.remove_track(t)
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    try:
        TRKX.set_display_name(track, "Dance")
    except Exception:
        pass
    sec = add_section(track)
    if sec is None:
        fail("无法创建 SkeletalAnimation section")
        return False
    try:
        dur = int(round(float(anim.get_editor_property("sequence_length")) * fps))
    except Exception:
        dur = total
    end = min(dur, total)
    set_range(sec, 0, end)
    attached = False
    try:
        params = sec.get_editor_property("params")
        params.set_editor_property("animation", anim)
        sec.set_editor_property("params", params)
        got = sec.get_editor_property("params").get_editor_property("animation")
        attached = got is not None and got.get_path_name() == anim.get_path_name()
    except Exception as e:
        log("WARN: animation params 写入失败: %r" % e)
    if not attached:
        fail("舞蹈动画未挂上动画轨 (Skeleton 不一致?)")
    else:
        ok("dance track 0..%d -> %s" % (end, path_of(anim)))
    return attached


def rebuild_audio(seq, snd, total):
    if snd is None:
        fail("无 SoundWave, 跳过音频轨")
        return False
    tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack)
    track = tracks[0] if tracks else SEQX.add_track(seq, unreal.MovieSceneAudioTrack)
    clear_sections(track)
    sec = add_section(track)
    if sec is None:
        fail("无法创建 Audio section")
        return False
    set_range(sec, 0, total)
    bound = False
    for prop in ("sound", "Sound"):
        try:
            sec.set_editor_property(prop, snd)
            bound = True
            break
        except Exception:
            continue
    if not bound:
        fail("音频 section 未绑定 SoundWave")
    else:
        ok("audio track 0..%d -> %s" % (total, path_of(snd)))
    return bound


def rebuild_cuts(seq, timeline, cam_bindings, total):
    cuts = [c for c in timeline.get("cuts", []) if c.get("camera") in cam_bindings]
    if not cuts:
        cuts = [{"frame": 0, "end": total,
                 "camera": next(iter(cam_bindings)), "source": "fallback"}]
    tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    track = tracks[0] if tracks else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
    clear_sections(track)
    made = 0
    for c in cuts:
        sec = add_section(track)
        if sec is None:
            continue
        f0 = max(0, int(c["frame"]))
        f1 = min(total, int(c.get("end") or total))
        if f1 <= f0:
            continue
        set_range(sec, f0, f1)
        b = cam_bindings[c["camera"]]["binding"]
        try:
            bid = SEQX.get_binding_id(seq, b)
            sec.set_editor_property("camera_binding_id", bid)
            made += 1
            log("cut %d-%d -> %s (%s)" % (f0, f1, c["camera"], c.get("source")))
        except Exception as e:
            fail("cut %d-%d 绑定失败: %r" % (f0, f1, e))
    if made == 0:
        fail("CameraCutTrack 没有任何有效段")
    else:
        ok("camera cuts: %d" % made)
    return made


def save_all():
    unreal.EditorAssetLibrary.save_asset(MASTER_SEQ, only_if_is_dirty=False)
    unreal.EditorAssetLibrary.save_directory(DEST_CHAR, only_if_is_dirty=True)
    unreal.EditorAssetLibrary.save_directory(DEST_SEQ_DIR, only_if_is_dirty=True)
    try:
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    except Exception:
        try:
            unreal.EditorLevelLibrary.save_current_level()
        except Exception:
            pass
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    ok("saved all")


# ---------------- main ----------------

def main():
    log("=" * 66)
    log("CHUYING import | anim=%s axis=%s stride=%s force=%s dry=%s" %
        (ANIM_MODE, AXIS_MODE, KEY_STRIDE, FORCE, DRY))
    for f in (MANIFEST, TIMELINE):
        if not os.path.isfile(f):
            raise RuntimeError("缺少输入文件: %s" % f)
    with open(MANIFEST, "r", encoding="utf-8") as fp:
        manifest = json.load(fp)
    with open(TIMELINE, "r", encoding="utf-8") as fp:
        timeline = json.load(fp)
    fps = int(round(float(timeline["fps"])))
    total = int(timeline["duration_frames"])
    log("source: fps=%d frames=%d (%.2fs) cameras=%d lights=%d cuts=%d" %
        (fps, total, float(timeline.get("duration_sec") or 0),
         len(timeline.get("cameras", [])), len(timeline.get("lights", [])),
         len(timeline.get("cuts", []))))
    log("audio: %s" % (timeline.get("audio") or {}).get("preferred_wav"))
    if DRY:
        log("DRY-RUN: 不写任何 UE 资产")
        return

    # 1. 资产导入
    mesh, skel = import_model(manifest)
    anim = import_animation(manifest, skel)
    snd = import_music(timeline)
    ensure_materials()
    if mesh is None:
        raise RuntimeError("模型不可用, 终止")

    # 2. 关卡 + Actor
    char_root = (timeline.get("character") or {}).get("root") or [0.0, 0.0, 0.0]
    ensure_map()
    ensure_environment()
    actor = ensure_character(mesh, timeline)
    cams = ensure_cameras(timeline, char_root)
    lights = ensure_lights(timeline, char_root)
    if actor is None or not cams:
        raise RuntimeError("角色或相机 Actor 创建失败, 终止")

    # 3. 主序列
    seq = ensure_master(fps, total)
    char_binding = binding_for(seq, actor, LEVEL_LABEL_PREFIX + "Miku")
    rebuild_animation(char_binding, anim, fps, total, "Miku")

    for name, item in cams.items():
        b = binding_for(seq, item["actor"], item["label"])
        item["binding"] = b
        keys = item["spec"].get("keys") or []
        rebuild_transform(b, keys, total, name, char_root)
        # Blender 相机 lens_mm 是逐帧动画, 静态设第一帧会丢变焦
        rebuild_float_track(b, keys, total, name, "CurrentFocalLength",
                            "CineCameraComponent.CurrentFocalLength", "lens_mm")
    for name, item in lights.items():
        b = binding_for(seq, item["actor"], item["label"])
        keys = item["spec"].get("keys") or []
        rebuild_transform(b, keys, total, name, char_root, with_rotation=False)
        rebuild_float_track(b, keys, total, name, "Intensity",
                            "LightComponent.Intensity", "energy", mul=20.0)

    rebuild_audio(seq, snd, total)
    rebuild_cuts(seq, timeline, cams, total)

    # 4. 落盘
    if FAILS:
        log("有 %d 项失败, 跳过保存以免留半成品" % len(FAILS))
        return
    save_all()
    log("master -> %s" % MASTER_SEQ)
    log("map    -> %s" % MAP_PATH)


try:
    main()
except Exception as e:
    fail("FATAL: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    log("-" * 66)
    log("TOTAL=%s FAIL=%d elapsed=%.1fs" %
        ("PASS" if not FAILS else "FAIL", len(FAILS), time.time() - T0))
    for f in FAILS:
        log("  - %s" % f)
    out = report_path("ChuyingImport_result.txt")
    with open(out, "w", encoding="utf-8") as fp:
        fp.write("\n".join(LINES) + "\n")
    unreal.log("[CHUYING] report -> %s" % out)
