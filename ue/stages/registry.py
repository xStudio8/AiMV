# -*- coding: utf-8 -*-
"""音乐 MV 阶段契约注册表（单一事实来源）。

模块功能：定义 12 个阶段的契约元数据与 alias，并提供 --list/--check 路径门禁。
12 个阶段 = 《Docs/AI音乐MV工作流.md》的 12 个章节，字段:
  id             稳定标识 (sNN_slug)
  name           中文阶段名（与文档章节同名）
  doc            文档锚点 "Docs/AI音乐MV工作流.md / <章节>"
  status         active | thin | planned
  sides          涉及端 ("blender", "ue")
  implemented_by 实现文件路径（相对 Scripts/MV），缺失即为契约破口

本模块只读，不改动任何文件；check() 返回 (level, label, detail) 列表，
level ∈ OK | WARN | FAIL | INFO。

用法（在 Scripts/MV 下）:
  python ue\\stages\\registry.py --list
  python ue\\stages\\registry.py --check [--strict] [--json]
  python -m ue.stages.registry --check
"""
import json
import os
import re
import sys
import uuid

_MV_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
from contract.sections import (  # noqa: E402
    load as load_sections, to_frames, validate as validate_sections,
)
from contract.shot_plan import plan_song_shots, validate_plan  # noqa: E402

DOC = "Docs/AI音乐MV工作流.md"

STAGE_STATUSES = ("active", "thin", "planned")
STAGE_ID_RE = re.compile(r"^s\d{2}_[a-z0-9_]+$")

STAGES = (
    {
        "id": "s01_preprod",
        "name": "前期: 分镜 / 节奏 / 音乐对齐",
        "doc": DOC + " / 前期: 分镜 / 节奏 / 音乐对齐",
        "status": "active",
        "sides": ("blender",),
        "implemented_by": (
            "workflow/s01_preprod/suno_parse.py",
            "workflow/s01_preprod/detect_bpm.py",
            "workflow/s01_preprod/shot_breakdown.py",
            "workflow/s01_preprod/build.py",
            "workflow/s01_preprod/dcc_breakdown.py",
            "workflow/s01_preprod/beat_snap.py",
            "contract/sections.py",
            "contract/beats.py",
            "ue/timeline.py",
        ),
    },
    {
        "id": "s02_model",
        "name": "角色与道具建模",
        "doc": DOC + " / 角色与道具建模",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "workflow/s02_model/adapters/mmd/import_mmd_fbx.py",
            "workflow/s02_model/adapters/mmd/import_vrm4u_auto.py",
            "workflow/s02_model/post_import_check.py",
            "workflow/s02_model/adapters/mmd/export_mmd_from_blender.py",
            "tools/dcc_blender/write_handoff.py",
            "workflow/s02_model/adapters/cc5/import_cc5_character.py",
            "workflow/s02_model/adapters/chuying/export_chuying_fbx.py",
            "workflow/s02_model/adapters/chuying/export_chuying_materials.py",
            "workflow/s02_model/adapters/cc5/standardize_external_model.py",
            "workflow/s02_model/wardrobe/build_wardrobe.py",
            "workflow/s02_model/wardrobe/switch_wardrobe.py",
            "workflow/s02_model/adapters/chuying/apply_chuying_outfit.py",
            "workflow/s02_model/adapters/humgen/generate_humgen_roles.py",
            "workflow/s02_model/metahuman/auto_character_setup.py",
            "workflow/s02_model/ue_material/pbr_loader.py",
            "workflow/s02_model/ue_material/ue_material_templates.py",
            "workflow/s02_model/adapters/chuying/import_chuying_mv.py",
            "contract/outfit_map.json",
            "ue/import_handoff.py",
        ),
    },
    {
        "id": "s03_rig",
        "name": "角色 Rig 绑定",
        "doc": DOC + " / 角色 Rig 绑定",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "workflow/s03_rig/setup_standard_rig.py",
            "workflow/s03_rig/mv_02_rig_standard.py",
            "workflow/s03_rig/rig_library_setup.py",
            "workflow/s03_rig/dcc_bindings.py",
            "workflow/s03_rig/rig_validation.py",
            "workflow/s02_model/metahuman/bind_to_metahuman.py",
        ),
    },
    {
        "id": "s04_anim",
        "name": "角色动画",
        "doc": DOC + " / 角色动画",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "workflow/s04_anim/retarget/retarget_gasp_to_standard.py",
            "workflow/s04_anim/retarget/retarget_to_fbx_model.py",
            "workflow/s04_anim/retarget/retarget_m2u_to_vrm.py",
            "workflow/s04_anim/retarget/optimize_retarget.py",
            "workflow/s04_anim/import_gasp_animations.py",
            "workflow/s04_anim/import_morro_motion.py",
            "workflow/s04_anim/mv_03_anim_standard.py",
            "workflow/s04_anim/build.py",
            "workflow/s04_anim/dcc_anim.py",
            "workflow/s02_model/adapters/chuying/export_chuying_timeline.py",
        ),
    },
    {
        "id": "s05_set",
        "name": "场景资产",
        "doc": DOC + " / 场景资产",
        "status": "active",
        "sides": ("blender",),
        "implemented_by": (
            "workflow/s05_set/mv_04_set_standard.py",
            "workflow/s05_set/build.py",
            "workflow/s05_set/dcc_build.py",
            "workflow/s05_set/dcc_layout.py",
            "workflow/s05_set/verify_hm08_layout.py",
        ),
    },
    {
        "id": "s06_pcg",
        "name": "程序化生成",
        "doc": DOC + " / 程序化生成",
        "status": "thin",
        "sides": ("ue",),
        "implemented_by": (
            "workflow/s06_pcg/proc_gen.py",
            "workflow/s06_pcg/steps.py",
        ),
    },
    {
        "id": "s07_fx",
        "name": "特效",
        "doc": DOC + " / 特效",
        "status": "thin",
        "sides": ("ue",),
        "implemented_by": (
            "workflow/s07_fx/fx_artist.py",
            "workflow/s07_fx/steps.py",
        ),
    },
    {
        "id": "s08_light",
        "name": "灯光",
        "doc": DOC + " / 灯光",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "vendor/cc5/mv_light_beats.py",
            "vendor/cc5/_light_beats_common.py",
            "workflow/s08_light/three_point_light.py",
            "workflow/s08_light/relight_all_stages.py",
            "workflow/s08_light/build.py",
            "contract/light_presets.py",
            "contract/light_presets.json",
        ),
    },
    {
        "id": "s09_camera",
        "name": "相机",
        "doc": DOC + " / 相机",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "workflow/s09_camera/mv_master_cams.py",
            "workflow/s09_camera/refine_shot_cams.py",
            "workflow/s09_camera/fix_camera_lookat.py",
            "workflow/s09_camera/fix_chuying_camera_aim.py",
            "workflow/s09_camera/build.py",
            "workflow/s09_camera/dcc_cams.py",
            "ue/stages/assemble.py",
        ),
    },
    {
        "id": "s10_color",
        "name": "色彩管理",
        "doc": DOC + " / 色彩管理",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "workflow/s10_color/colorist.py",
            "workflow/s02_model/adapters/chuying/preview_chuying_colors.py",
        ),
    },
    {
        "id": "s11_render",
        "name": "渲染",
        "doc": DOC + " / 渲染",
        "status": "active",
        "sides": ("blender", "ue"),
        "implemented_by": (
            "ue/render_mv.py",
            "workflow/s11_render/verify_render_frames.py",
            "workflow/s11_render/render_config.py",
            "workflow/s11_render/ue_mrq_render.py",
            "workflow/s11_render/render_full.py",
            "workflow/s11_render/render_mv_frames.py",
            "workflow/s11_render/render_shots.py",
            "workflow/s11_render/pp_config.py",
            "workflow/s11_render/pp_track.py",
            "workflow/s11_render/setup_exr_passes.py",
            "workflow/_ue_tools/config_pp.py",
            "workflow/s11_render/dcc_render.py",
            "workflow/s11_render/steps.py",
        ),
    },
    {
        "id": "s12_post",
        "name": "后期",
        "doc": DOC + " / 后期",
        "status": "thin",
        "sides": ("ue",),
        "implemented_by": (
            "workflow/s12_post/compositor.py",
            "workflow/s12_post/subtitle.py",
            "workflow/s12_post/deliver.py",
            "workflow/s12_post/steps.py",
        ),
    },
)

# 旧步骤编号 → 阶段 id。来源: workflow/*/steps.py 的 @step("C*/D*")
ALIASES = {
    "C1": "s02_model",
    "C2": "s04_anim",
    "C3": "s02_model",
    "D1": "s05_set",
    "D2": "pipelines",
    "D3": "s09_camera",
    "D4": "s11_render",
    "S1": "pipelines",
    "S2": "s03_rig",
    "S3": "s09_camera",
    "S4": "s08_light",
    "S5": "s01_preprod",
    "S6": "s11_render",
    "S11-1": "s11_render",
    "S11-2": "s11_render",
    "S11-4": "s11_render",
}

UNRESOLVED_ALIASES = (
    ("C4", "s02_model", "declared in docstring, no @step registered"),
)

KERNEL_MODULES = (
    "mv_common.py",
    "mv_log.py",
    "mv_match.py",
    "mv_paths.py",
    "mv_report.py",
    "mv_sections.py",
    "mv_dcc_core.py",
    "mv_timeline.py",
)

PUBLIC_ENTRIES = (
    "mv_pipeline.py",
    "render_mv.py",
    "verify_mv_pipeline.py",
)

VIRTUAL_TARGETS = ("pipelines", "qa")
ROOT_MAX_SHOWN = 5

USAGE = """阶段契约注册表

用法:
  python ue\\stages\\registry.py --list            列出 12 阶段与状态
  python ue\\stages\\registry.py --check           校验契约, 有 FAIL 时退出 1
  python ue\\stages\\registry.py --check --strict  根目录散落脚本 + steps.py 也计 FAIL
  python ue\\stages\\registry.py --check --json    以 JSON 输出校验结果
  python -m ue.stages.registry --check            等价写法
"""


def _mv_root(mv_root):
    """默认取本文件所在包的上层目录 (Scripts/MV)。"""
    if mv_root:
        return os.path.abspath(mv_root)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


SONG_CONFIG_FILE = "song.json"
SECTIONS_FILE = "sections.json"
CAMERA_ORDER = ("Wide", "Close", "Side", "High")
CAMERA_LABELS = {name: "MV_Cam_%s" % name for name in CAMERA_ORDER}
LIGHT_LABELS = ("MV_Light_Key", "MV_Light_Fill", "MV_Light_Rim")


def _normalize_model_name(value):
    """主序列/Actor 命名：去 SKM_/SK_ 前缀与 _Apose 后缀，保证多模型互不覆盖。"""
    name = str(value or "Model").rsplit("/", 1)[-1]
    low = name.lower()
    if low.endswith("_apose"):
        name = name[:-len("_apose")]
        low = name.lower()
    if low.startswith("skm_"):
        name = name[4:]
    elif low.startswith("sk_"):
        name = name[3:]
    return name or "Model"


def _stable_binding_id(song_id, kind, label):
    key = "mv-binding/v1/%s/%s/%s" % (song_id, kind, label)
    return uuid.uuid5(uuid.NAMESPACE_URL, key).hex


def _binding(song_id, kind, label, **extra):
    item = {
        "binding_id": _stable_binding_id(song_id, kind, label),
        "label": label,
        "kind": kind,
        "spawnable": True,
    }
    item.update(extra)
    return item


def _camera_enum(value, default):
    text = str(value or "")
    for name in CAMERA_ORDER:
        if text.endswith(name):
            return name
    return default


def _has_shot_data(sections):
    beats = sections.get("beats")
    if isinstance(beats, dict) and beats.get("beats"):
        return True
    for sec in sections.get("sections") or []:
        if isinstance(sec, dict) and ("energy" in sec or "light" in sec):
            return True
    return False


def _quarter_cuts(frame_start, frame_end, camera_bindings):
    span = frame_end - frame_start
    bounds = [frame_start + span * i // len(CAMERA_ORDER)
              for i in range(len(CAMERA_ORDER) + 1)]
    bounds[-1] = frame_end
    return [{
        "camera": camera,
        "start_frame": bounds[i],
        "end_frame": bounds[i + 1],
        "binding_id": camera_bindings[camera],
    } for i, camera in enumerate(CAMERA_ORDER)]


def load_song_config(song_id, config_root=None):
    """读取唯一配置源 Scripts/MV/config/<song_id>/song.json。"""
    root = config_root or os.path.join(_mv_root(None), "config")
    path = os.path.join(root, song_id, SONG_CONFIG_FILE)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise RuntimeError("歌曲配置必须是 JSON 对象: %s" % path)
    return data


def build_assembly_plan(song_id, handoff, sections=None, config_root=None, config=None):
    """从唯一配置源生成纯数据装配计划；不调用 unreal，不启动 Blender。

    包含段落帧表、短歌裁剪后的帧范围、多模型隔离命名、节拍/能量驱动镜头切分，
    以及全部 spawnable 绑定。段落无 energy/light 且无 beats 时回退四等分。
    binding_id 由 song_id/kind/label 稳定派生，重复装配不会追加新绑定。
    """
    cfg = dict(config if config is not None else load_song_config(song_id, config_root))
    root = config_root or os.path.join(_mv_root(None), "config")
    if sections is None:
        sections = load_sections(os.path.join(root, song_id, SECTIONS_FILE))
    errs = validate_sections(sections)
    if errs:
        raise RuntimeError("sections.json: %s" % "; ".join(errs))

    fps = int(sections["fps"])
    frames = to_frames(sections)
    frame_start = 0
    frame_end = int(frames[-1][2]) if frames else 0
    duration_s = cfg.get("duration_s") or sections.get("duration_s")
    if duration_s:
        frame_end = min(frame_end, int(round(float(duration_s) * fps)))
    trim_frames = int(cfg.get("trim_frames") or 0)
    if trim_frames > 0:
        frame_end = min(frame_end, trim_frames)
    frame_end = max(frame_end, frame_start + 1)

    mesh_name = _normalize_model_name(handoff.mesh_asset)
    characters = cfg.get("characters") or [{"id": mesh_name}]
    model_names = []
    actor_labels = []
    for ch in characters:
        if isinstance(ch, dict):
            raw = ch.get("model") or ch.get("mesh") or ch.get("id") or ch.get("name")
            label = ch.get("label") or ch.get("actor") or raw
        else:
            raw = ch
            label = ch
        name = _normalize_model_name(raw)
        if name in model_names:
            continue
        model_names.append(name)
        actor_labels.append(str(label or name))
    if not model_names:
        model_names = [mesh_name]
        actor_labels = [mesh_name]

    base = "/Game/MV/Sequences/%s" % song_id
    master_sequences = ["%s/MV_Master_%s" % (base, name) for name in model_names]
    bindings = [_binding(song_id, "character", label, model=name)
                for label, name in zip(actor_labels, model_names)]
    camera_bindings = {}
    for camera in CAMERA_ORDER:
        item = _binding(song_id, "camera", CAMERA_LABELS[camera], camera=camera)
        camera_bindings[camera] = item["binding_id"]
        bindings.append(item)
    for label in LIGHT_LABELS:
        bindings.append(_binding(song_id, "light", label))

    shot_plan_source = "quarters"
    shot_plan_note = "no section energy/light/beats; using four equal quarters"
    camera_cuts = []
    if _has_shot_data(sections):
        try:
            planned = plan_song_shots(sections, frame_end=frame_end)
            plan_errs = validate_plan(planned, frame_start, frame_end)
        except Exception as e:
            planned = []
            plan_errs = ["%s: %s" % (type(e).__name__, e)]
        if plan_errs:
            shot_plan_note = "shot plan invalid: %s; using four equal quarters" % "; ".join(plan_errs)
        else:
            for cut in planned:
                camera = _camera_enum(cut.get("camera"), "Wide")
                camera_cuts.append({
                    "camera": camera,
                    "start_frame": int(cut["start_frame"]),
                    "end_frame": int(cut["end_frame"]),
                    "binding_id": camera_bindings[camera],
                    "section_id": cut.get("section_id"),
                })
            shot_plan_source = "beat"
            shot_plan_note = ""
    if not camera_cuts:
        camera_cuts = _quarter_cuts(frame_start, frame_end, camera_bindings)

    section_rows = []
    for sid, st, en in frames:
        raw = next((s for s in sections["sections"] if s.get("id") == sid), {})
        section_rows.append({
            "id": sid,
            "start_frame": int(st),
            "end_frame": int(en),
            "camera": _camera_enum(raw.get("cam"), "Wide"),
            "light": raw.get("light") or "neutral",
        })

    return {
        "song_id": song_id,
        "config_source": os.path.join(root, song_id),
        "fps": fps,
        "frame_start": frame_start,
        "frame_end": frame_end,
        "master_sequences": master_sequences,
        "models": model_names,
        "model_isolation": len(model_names) > 1,
        "bindings": bindings,
        "camera_cuts": camera_cuts,
        "shot_plan_source": shot_plan_source,
        "shot_plan_note": shot_plan_note,
        "sections": section_rows,
        "music_track": cfg.get("music_asset") or sections.get("audio") or "",
        "mesh_asset": handoff.mesh_asset,
    }


def _root_py(mv_root):
    """Scripts/MV 根目录下的 .py 文件名（排序）。"""
    try:
        names = os.listdir(mv_root)
    except OSError:
        return []
    return sorted(n for n in names
                  if n.endswith(".py") and os.path.isfile(os.path.join(mv_root, n)))


def unplaced(mv_root=None):
    """根目录里既不是内核模块、也不是公开入口的脚本。"""
    root = _mv_root(mv_root)
    skip = set(KERNEL_MODULES) | set(PUBLIC_ENTRIES)
    return [n for n in _root_py(root) if n not in skip]


def check(mv_root=None, strict=False):
    """校验阶段契约。

    返回 list[(level, label, detail)]，level ∈ OK | WARN | FAIL | INFO。
    strict=True 时根目录散落脚本升级为 FAIL，且 active/thin 阶段必须含 steps.py。
    """
    root = _mv_root(mv_root)
    sroot = os.path.join(root, "workflow")
    rows = []

    def add(level, label, detail=""):
        rows.append((level, label, detail))

    seen_ids = set()
    id_problems = 0
    for st in STAGES:
        sid = str(st.get("id", ""))
        if not STAGE_ID_RE.match(sid):
            add("FAIL", "id 格式 %s" % (sid or "<空>"),
                "需匹配 %s" % STAGE_ID_RE.pattern)
            id_problems += 1
        if sid in seen_ids:
            add("FAIL", "id 重复 %s" % sid)
            id_problems += 1
        seen_ids.add(sid)
    if not id_problems:
        add("OK", "阶段 id", "%d 个 id 唯一且格式合规" % len(STAGES))

    counts = {k: 0 for k in STAGE_STATUSES}
    status_bad = 0
    dir_missing = []
    for st in STAGES:
        sid = st.get("id", "")
        status = st.get("status")
        if status not in counts:
            add("FAIL", "状态词汇 %s" % sid, "未知 status=%r" % (status,))
            status_bad += 1
        else:
            counts[status] += 1
        d = os.path.join(sroot, sid) if sid else ""
        if not sid or not os.path.isdir(d) or not os.path.isfile(os.path.join(d, "__init__.py")):
            dir_missing.append(sid or "<空>")
    if not status_bad:
        add("OK", "状态词汇", "active=%d thin=%d planned=%d" %
            (counts["active"], counts["thin"], counts["planned"]))
    if not dir_missing:
        add("OK", "阶段目录", "%d/%d 含 __init__.py" % (len(STAGES), len(STAGES)))
    else:
        add("FAIL", "阶段目录", "缺 __init__.py: %s" % ", ".join(dir_missing))

    owners = {}
    path_bad = 0
    for st in STAGES:
        sid = st.get("id", "")
        paths = tuple(st.get("implemented_by") or ())
        if st.get("status") == "planned" and paths:
            add("FAIL", "planned 不应有实现 %s" % sid, "%d 条" % len(paths))
            path_bad += 1
        for rel_path in paths:
            if rel_path in owners:
                add("FAIL", "路径重复认领 %s" % rel_path,
                    "%s / %s" % (owners[rel_path], sid))
                path_bad += 1
                continue
            owners[rel_path] = sid
            if not os.path.exists(os.path.join(root, rel_path.replace("/", os.sep))):
                add("FAIL", "实现路径缺失 %s" % rel_path, sid)
                path_bad += 1
    if not path_bad:
        add("OK", "已归位路径", "%d 条路径存在且未被重复认领" % len(owners))

    alias_bad = 0
    known = set(seen_ids) | set(VIRTUAL_TARGETS)
    for alias, target in ALIASES.items():
        if target not in known:
            add("FAIL", "alias 指向未知 %s" % alias, repr(target))
            alias_bad += 1
    if not alias_bad:
        add("OK", "alias 映射", "%d 个 alias 全部指向已知阶段" % len(ALIASES))

    stray = unplaced(root)
    if stray:
        shown = ", ".join(stray[:ROOT_MAX_SHOWN])
        more = "" if len(stray) <= ROOT_MAX_SHOWN else " …"
        add("FAIL" if strict else "INFO", "根目录散落脚本",
            "%d 个未归位: %s%s" % (len(stray), shown, more))
    else:
        add("OK", "根目录散落脚本", "无未归位脚本")

    if strict:
        no_steps = []
        for st in STAGES:
            if st.get("status") in ("active", "thin"):
                d = os.path.join(sroot, st.get("id", ""))
                if not os.path.isfile(os.path.join(d, "steps.py")):
                    no_steps.append(st.get("id", ""))
        if no_steps:
            add("FAIL", "steps.py 缺失（strict）", ", ".join(no_steps))
        else:
            add("OK", "steps.py（strict）", "active/thin 阶段均含 steps.py")

    return rows


def summary(mv_root=None):
    """一行汇总: STAGES/ACTIVE/THIN/PLANNED/UNPLACED（全部现算）。"""
    counts = {k: 0 for k in STAGE_STATUSES}
    for st in STAGES:
        if st.get("status") in counts:
            counts[st["status"]] += 1
    return "STAGES=%d ACTIVE=%d THIN=%d PLANNED=%d UNPLACED=%d" % (
        len(STAGES), counts["active"], counts["thin"], counts["planned"],
        len(unplaced(mv_root)))


def main(argv):
    args = list(argv or ())
    if any(a in ("-h", "--help") for a in args):
        sys.stdout.write(USAGE)
        return 0
    if not args:
        sys.stdout.write(USAGE)
        return 2
    known_args = ("--list", "--check", "--strict", "--json")
    unknown = [a for a in args if a not in known_args]
    if unknown:
        sys.stdout.write("未知参数: %s\n" % " ".join(unknown))
        sys.stdout.write(USAGE)
        return 2
    do_list = "--list" in args
    do_check = "--check" in args
    if not do_list and not do_check:
        sys.stdout.write(USAGE)
        return 2

    root = _mv_root(None)
    if do_list:
        for st in STAGES:
            sys.stdout.write("%-14s %-8s %s\n" % (st.get("id", ""), st.get("status", ""),
                                                 st.get("name", "")))
        sys.stdout.write(summary(root) + "\n")

    if not do_check:
        return 0

    rows = check(mv_root=root, strict="--strict" in args)
    if "--json" in args:
        sys.stdout.write(json.dumps(
            [{"level": lv, "label": lb, "detail": dt} for lv, lb, dt in rows],
            ensure_ascii=False, indent=2) + "\n")
    else:
        for lv, lb, dt in rows:
            sys.stdout.write("[%s] %-42s %s\n" % (lv, lb, dt))
    sys.stdout.write(summary(root) + "\n")
    return 1 if any(lv == "FAIL" for lv, _, _ in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
