# -*- coding: utf-8 -*-
"""US2 装配执行层：把纯数据计划落到 Sequencer，绑定只用 spawnable。

模块功能：消费 registry.build_assembly_plan() 的结果，按稳定 label 去重，
创建角色/相机/灯光 spawnable 绑定与四机位 CameraCut 段。不启动 Blender。
"""
try:
    import unreal
except ImportError:  # 纯数据/静态测试可导入本模块的纯函数
    unreal = None

from ue.spawnable import spawn_actor_binding, binding_id, binding_key

SEQX = getattr(unreal, "MovieSceneSequenceExtensions", None) if unreal else None
TRKX = getattr(unreal, "MovieSceneTrackExtensions", None) if unreal else None


def merge_bindings(existing, planned):
    """重跑幂等合并：binding_id 相同即视为同一绑定，不重复追加。"""
    out = []
    seen = set()
    for raw in list(existing or []) + list(planned or []):
        item = dict(raw or {})
        key = item.get("binding_id") or (
            item.get("kind"), item.get("label"))
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _require_unreal():
    if unreal is None or SEQX is None:
        raise RuntimeError("assemble.execute_plan 必须在 UE Python 环境执行")


def _load_sequence(plan, cfg):
    path = (cfg or {}).get("MASTER_SEQ") or (plan.get("master_sequences") or [None])[0]
    if not path:
        raise RuntimeError("装配计划缺少主序列路径")
    seq = None
    for loader in (
            lambda: unreal.EditorAssetLibrary.load_asset(path),
            lambda: unreal.load_asset(path),
            lambda: unreal.load_object(None, path + ".LevelSequence")):
        try:
            seq = loader()
        except Exception:
            seq = None
        if seq is not None:
            break
    if seq is None:
        raise RuntimeError("主序列不存在: %s" % path)
    return seq


def _existing_binding_names(seq):
    names = {}
    try:
        bindings = SEQX.get_bindings(seq)
    except Exception:
        bindings = []
    for binding in bindings or []:
        try:
            names[str(binding.get_name())] = binding
        except Exception:
            continue
    return names


def _find_actor(label):
    for actor in unreal.EditorLevelLibrary.get_all_level_actors():
        try:
            if actor.get_actor_label() == label:
                return actor
        except Exception:
            continue
    raise RuntimeError("场景缺少装配目标 Actor: %s" % label)


def ensure_spawnable_bindings(plan, seq):
    """按计划创建绑定；已存在的 label 直接复用，不产生重复绑定。"""
    existing = _existing_binding_names(seq)
    result = {}
    for spec in plan.get("bindings") or []:
        label = spec.get("label")
        if label in existing:
            result[label] = existing[label]
            continue
        actor = _find_actor(label)
        result[label] = spawn_actor_binding(seq, actor, label)
    return result


def _camera_track(seq):
    tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    if tracks:
        return tracks[0]
    return seq.add_track(unreal.MovieSceneCameraCutTrack)


def write_camera_cuts(plan, seq, bindings):
    """四机位轨按稳定 binding_id 写入；重复执行先清旧段再写新段。"""
    track = _camera_track(seq)
    for section in list(TRKX.get_sections(track)):
        TRKX.remove_section(track, section)
    for cut in plan.get("camera_cuts") or []:
        label = "MV_Cam_%s" % cut["camera"]
        binding = bindings.get(label)
        if binding is None:
            raise RuntimeError("相机绑定缺失: %s" % label)
        section = TRKX.add_section(track)
        start, end = int(cut["start_frame"]), int(cut["end_frame"])
        try:
            unreal.MovieSceneSectionExtensions.set_range(section, start, end)
        except Exception:
            # 回退必须先扩结束帧：新建段的默认范围是 [0,0]，先设 start 会被 UE 钳到 0。
            section.set_end_frame(end)
            section.set_start_frame(start)
        oid = binding_id(seq, binding)
        # UE 5.8 的属性名为 camera_binding_id；旧名保留为回退，兼容既有引擎版本。
        for setter in (
                lambda: section.set_editor_property("camera_binding_id", oid),
                lambda: section.set_editor_property("camera_cut_binding_id", oid)):
            try:
                setter()
                break
            except Exception:
                continue
        else:
            raise RuntimeError("CameraCut 绑定写入失败: %s" % label)
    return track


def execute_plan(plan, cfg=None):
    """在已有主序列上落绑定与镜头轨；失败直接抛错，不回退 possessable。"""
    _require_unreal()
    seq = _load_sequence(plan, cfg)
    bindings = ensure_spawnable_bindings(plan, seq)
    # binding_key 只用于验证真实 Guid 可用，不参与去重（label 才是稳定键）。
    for binding in bindings.values():
        binding_key(binding)
    write_camera_cuts(plan, seq, bindings)
    return {
        "master_sequence": (cfg or {}).get("MASTER_SEQ")
        or (plan.get("master_sequences") or [None])[0],
        "bindings": len(bindings),
        "camera_cuts": len(plan.get("camera_cuts") or []),
    }
