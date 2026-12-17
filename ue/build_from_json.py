# -*- coding: utf-8 -*-
"""ue/build_from_json.py — 契约解释器（UE 侧通用构建入口）。

职责边界（2026-12-14 三层架构铁律）：
  - 只做机械翻译：episode.json 的每个字段 → UE API 调用
  - 不做任何创作决策（不选资产、不算时长、不判断情绪）
  - 遇错即 fail（契约在创作层已校验通过），不自行纠错

输入：MV_EPISODE_JSON（contract/episode.json 的相对/绝对路径）
产出：关卡（已存在则加载）+ 主序列（Spawnable 相机 + Spawnable 角色
      + 动画轨/变换轨/事件轨 + 切镜轨）

复用约定：舞台装配沿用 ue/pipeline.py / assemble.py 的现有实现；
本解释器只负责"按契约逐 shot 翻译"，装配差异以 TODO 标注。

可测性：校验/翻译分支为纯函数（loader 注入），mock 单测不 import unreal；
build() 内的 unreal 调用只在 UE 环境执行。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.episode_checks import validate_episode  # noqa: E402

EPISODE_REL = os.environ.get("MV_EPISODE_JSON") or "contract/episode.json"


def load_episode():
    # 相对路径按 MV 根（Scripts/MV）解析；contract/paths.resolve 按 PROJECT
    # 解析，供渲染输出等工程级路径用，契约文件不适用
    path = EPISODE_REL if os.path.isabs(EPISODE_REL) else os.path.join(MV, EPISODE_REL)
    path = os.path.normpath(path)
    if not os.path.isfile(path):
        raise FileNotFoundError("契约文件不存在: %s" % path)
    with open(path, encoding="utf-8") as f:
        ep = json.load(f)
    errors, warnings = validate_episode(ep)
    for w in warnings:
        print("WARN %s" % w, file=sys.stderr)
    if errors:
        raise ValueError("契约校验失败: %s" % "; ".join(errors))
    return ep


def check_episode_assets(ep, exists, skeleton_match=None):
    """逐 shot 校验资产存在性与骨架匹配；返回错误列表（空=可构建）。

    exists(game_path) → bool：资产存在性探测，注入便于 mock 测试。
    skeleton_match(mesh_path, anim_path) → bool：骨架匹配探针，注入；
    缺省用 skeleton_compat 纯字符串口径（离线回退）。UE 内实跑必须传
    真实比对（Skeleton 资产级），字符串口径对 Manny 系命名会误报。
    """
    if skeleton_match is None:
        skeleton_match = skeleton_compat
    errors = []
    for shot in ep.get("shots", []):
        sid = shot.get("shot_id", "<无 shot_id>")
        actor = shot.get("actor") or {}
        for field in ("asset", "anim"):
            p = actor.get(field)
            if p and not exists(p):
                errors.append("shot %s: actor.%s 资产不存在: %s" % (sid, field, p))
        mesh, anim = actor.get("asset"), actor.get("anim")
        if mesh and anim and exists(mesh) and exists(anim) and not skeleton_match(mesh, anim):
            errors.append("shot %s: anim 骨架与角色不匹配: %s vs %s" % (sid, anim, mesh))
        for i, it in enumerate(shot.get("interactions") or []):
            if it.get("type") == "spawn_actor" and it.get("asset") and not exists(it["asset"]):
                errors.append("shot %s: interactions[%d].asset 资产不存在: %s"
                              % (sid, i, it["asset"]))
    return errors


def skeleton_compat(mesh_path, anim_path):
    """骨架兼容的离线字符串口径（仅无 loader 时回退）。

    目录约定：Motions/Retargeted_<骨架>/<角色前缀>_<动作名>。
    UE 内实跑一律用 ue_skeleton_match（Skeleton 资产精确比对），
    本函数对 MM_*/Manny 系官方命名会误报，不可在 UE 环境使用。
    """
    parts = anim_path.rsplit("/", 1)
    anim_name = parts[-1] if parts else ""
    mesh_name = mesh_path.rsplit("/", 1)[-1]
    if mesh_name.startswith("SK_"):
        prefix = mesh_name[len("SK_"):].split("_")[0]
        return anim_name.startswith(prefix) or anim_name.startswith(mesh_name[len("SK_"):])
    return anim_name.startswith(mesh_name)


def ue_skeleton_match(mesh_path, anim_path):
    """Skeleton 资产级精确比对（UE 环境内调用）。"""
    import unreal
    mesh = unreal.EditorAssetLibrary.load_asset(mesh_path)
    anim = unreal.EditorAssetLibrary.load_asset(anim_path)
    try:
        mesh_skel = mesh.get_editor_property("skeleton")
    except Exception:
        mesh_skel = None
    try:
        anim_skel = anim.get_editor_property("skeleton")
    except Exception:
        anim_skel = None
    if not mesh_skel or not anim_skel:
        return False
    return anim_skel.get_path_name() == mesh_skel.get_path_name()


def build(ep):
    """契约 → 关卡 + 主序列。UE 环境内调用（import unreal 可用）。"""
    import unreal

    # 0. 资产存在性与骨架预检（遇错即 fail，不产出半成品）
    asset_errors = check_episode_assets(
        ep,
        exists=lambda p: unreal.EditorAssetLibrary.does_asset_exist(p),
        skeleton_match=ue_skeleton_match)
    if asset_errors:
        raise RuntimeError("契约资产预检失败: %s" % "; ".join(asset_errors))

    ep_id = ep["episode_id"]
    from contract.episode_render_inputs import episode_seq_path
    seq_path = episode_seq_path(ep_id)

    # 1. 关卡：契约 map 字段即渲染关卡；不存在即 fail（不猜测）
    level = ep["map"]
    if not unreal.EditorAssetLibrary.does_asset_exist(level):
        raise RuntimeError("契约 map 不存在: %s" % level)

    # 2. 主序列：逐 shot 机械翻译
    assets = unreal.AssetToolsHelpers.get_asset_tools()
    factory = unreal.LevelSequenceFactoryNew()
    if unreal.EditorAssetLibrary.does_asset_exist(seq_path):
        # 确定性重建：删除旧序列再重建，防多次构建绑定/轨追加
        unreal.EditorAssetLibrary.delete_asset(seq_path)
    seq = assets.create_asset(seq_path.rsplit("/", 1)[-1],
                              seq_path.rsplit("/", 1)[0],
                              unreal.LevelSequence, factory)
    seq.set_display_rate(unreal.FrameRate(ep["fps"], 1))

    for idx, shot in enumerate(ep["shots"]):
        cam = shot["camera"]
        actor = shot.get("actor") or {}
        # 相机 Spawnable：先出关卡实例并配置，再按实例入序列（5.8 无
        # spawnable_objects/get_object_template 可用，spawnable.py 同款）
        cam_binding = _bind_camera(seq, cam)
        if actor.get("asset"):
            actor_binding = _bind_actor(seq, actor)
            _write_anim_track(seq, actor_binding, actor, shot, ep["fps"])
            _write_transform_track(seq, actor_binding, actor, shot)
        _write_camera_movement(seq, cam_binding, cam, shot, ep["fps"])

        interactions = shot.get("interactions") or []
        if interactions:
            if os.environ.get("MV_BAKED"):
                # 017-C baked 双轨制：出厂渲染预计算关键帧，渲染期不跑运行时
                # 逻辑；事件轨只留审计标记（课程方案第六章）
                _apply_baked_interactions(seq, shot, ep["fps"],
                                          actor_binding=actor.get("asset") and actor_binding)
            _write_event_track(seq, shot)

        # 切镜轨：CameraCutSection 按契约帧区间（仅首镜 clear，防多镜互清）
        _write_camera_cut(seq, cam_binding, shot["cut_start"], shot["cut_end"],
                          clear=(idx == 0))

    unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
    _verify_sequence(seq, ep)
    unreal.log("[EpisodeBuild] %s 序列构建完成: %s" % (ep_id, seq_path))
    return seq


def _apply_baked_interactions(seq, shot, fps, actor_binding=None):
    """017-C baked 双轨制：把 interactions 预编译成关键帧写入序列。

    编译逻辑唯一出处 contract/interactions_baked.compile_baked；
    渲染期不跑运行时逻辑，重放两次末态一致（宪法 V 显性失败）。
    target 为契约 actor 的 asset 名时写 spawnable binding（装配期 Actor
    已销毁，spawnable 副本渲染期自建）；其余 target 走关卡 Actor 查找。
    """
    import unreal
    from contract.interactions_baked import compile_baked
    tracks, warnings = compile_baked(shot.get("interactions") or [], fps)
    for w in warnings:
        unreal.log_warning("[EpisodeBuild] shot %s: %s"
                           % (shot.get("shot_id", ""), w["message"]))
    actor_target = None
    actor_info = shot.get("actor") or {}
    if actor_binding and actor_info.get("asset"):
        actor_target = actor_info["asset"].rstrip("/").split("/")[-1]
    for t in tracks:
        if t["kind"] == "transform" and t["property"] == "rotation_yaw":
            if actor_target and t["target"] == actor_target:
                binding = actor_binding  # spawnable：渲染期自建副本
            else:
                actor = _find_level_actor(t["target"])
                if actor is None:
                    raise RuntimeError(
                        "baked 互动目标不在关卡: %s" % t["target"])
                binding = seq.add_possessable(actor)
            track = binding.add_track(unreal.MovieScene3DTransformTrack)
            sec = track.add_section()
            sec.set_range(shot["cut_start"], shot["cut_end"])
            channels = sec.get_all_channels()
            for f, yaw in t["keys"]:
                # 通道序 X=roll, Y=pitch, Z=yaw
                channels[5].add_key(unreal.FrameNumber(f), float(yaw))
            unreal.log("[EpisodeBuild] shot %s: baked rotation_yaw %d 键 → %s"
                       % (shot.get("shot_id", ""), len(t["keys"]), t["target"]))
        else:
            unreal.log_warning(
                "[EpisodeBuild] shot %s: baked %s/%s 暂不支持关键帧写入"
                % (shot.get("shot_id", ""), t["kind"], t["property"]))


def _find_level_actor(label):
    """按 ActorLabel 查找关卡 Actor（baked 互动目标）。"""
    import unreal
    for actor in unreal.EditorLevelLibrary.get_all_level_actors():
        try:
            if actor.get_actor_label() == label:
                return actor
        except Exception:
            continue
    return None


# orbit 角速度上限（°/s）：影视运镜常用值，防短切镜下相机转速过快
MAX_ANGULAR_SPEED_DEG_S = 30.0


def _camera_forward(rot):
    """契约 rot=(pitch,yaw,roll) → UE forward 单位向量。"""
    import math
    pitch, yaw = math.radians(float(rot[0])), math.radians(float(rot[1]))
    return (math.cos(pitch) * math.cos(yaw),
            math.cos(pitch) * math.sin(yaw), math.sin(pitch))


def _aim_rot(loc, target):
    """位置→瞄准 target 的契约 rot=(pitch,yaw,roll)。"""
    import math
    dx, dy, dz = (float(target[i]) - float(loc[i]) for i in range(3))
    return [math.degrees(math.atan2(dz, math.hypot(dx, dy))),
            math.degrees(math.atan2(dy, dx)), 0.0]


def _orbit_center(loc, rot):
    """初始视线与舞台中轴 x=y=0 的最近点：轨道圆心保持角色在画面内。"""
    fx, fy, fz = _camera_forward(rot)
    fxy2 = fx * fx + fy * fy
    if fxy2 < 1e-9:
        return [0.0, 0.0, float(loc[2])]
    t = max(1.0, -(float(loc[0]) * fx + float(loc[1]) * fy) / fxy2)
    return [float(loc[0]) + fx * t, float(loc[1]) + fy * t,
            float(loc[2]) + fz * t]


def _movement_keys(cam, shot, fps=30):
    """相机运动模板 → [(frame, loc, rot), ...]；static/未知返回空。

    orbit 总角度按角速度上限自适应（默认 30°/s，影视运镜常用值），
    movement_args.total_degrees 可显式覆盖——固定转 360° 在短切镜下
    角速度 120°/s 过快（017-C 实机验收发现的用户报告 bug）。
    """
    import math
    mv = cam.get("movement") or "static"
    if mv == "static":
        return []
    args = cam.get("movement_args") or {}
    cs, ce = int(shot["cut_start"]), int(shot["cut_end"])
    loc, rot = cam["loc"], cam["rot"]
    if mv in ("dolly_in", "dolly_out"):
        dist = float(args.get("dolly_distance", 150.0))
        fwd = _camera_forward(rot)
        sign = 1.0 if mv == "dolly_in" else -1.0
        start = [float(loc[i]) - sign * dist * fwd[i] for i in range(3)]
        return [(cs, start, rot), (ce, loc, rot)]
    if mv == "orbit":
        radius = float(args.get("orbit_radius", 300.0))
        steps = max(2, int(args.get("orbit_steps", 8)))
        duration_s = max(1, ce - cs) / float(fps)
        total_deg = float(args.get(
            "total_degrees",
            min(360.0, duration_s * MAX_ANGULAR_SPEED_DEG_S)))
        total = math.radians(total_deg)
        center = _orbit_center(loc, rot)
        base = math.atan2(float(loc[1]) - center[1],
                          float(loc[0]) - center[0])
        keys = []
        for i in range(steps + 1):
            f = cs + (ce - cs) * i // steps
            ang = base + total * i / steps
            pos = [center[0] + radius * math.cos(ang),
                   center[1] + radius * math.sin(ang), float(loc[2])]
            keys.append((f, pos, _aim_rot(pos, center)))
        return keys
    return []


def _write_camera_movement(seq, binding, cam, shot, fps=30):
    """相机运动模板（对齐 cutscene_agent Phase 6）：dolly_in/out/orbit → 相机变换轨。

    static 不写轨会落回 spawnable 默认原点（5.8 add_spawnable_from_instance
    不保留配置变换），故 static/未实现模板也写一个 cut_start 关键帧钉住机位。
    """
    import unreal
    mv = cam.get("movement") or "static"
    keys = _movement_keys(cam, shot, fps)
    if not keys:
        if mv != "static":
            # 契约合枚举但解释器未实现（pan/tilt/tracking 等）：显性降档为
            # static（信息留在 WARN），不 fail——契约合法只是运动暂缺（017-C 扩展）
            unreal.log("[EpisodeBuild] WARN shot %s: movement=%r 暂未实现运动模板，"
                       "落 static" % (shot["shot_id"], mv))
        keys = [(int(shot["cut_start"]), cam["loc"], cam["rot"])]
    cs, ce = shot["cut_start"], shot["cut_end"]
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    sec = track.add_section()
    sec.set_range(cs, ce)
    channels = sec.get_all_channels()
    if len(channels) < 6:
        raise RuntimeError("相机变换轨通道不足: %d" % len(channels))
    for f, kloc, krot in keys:
        # 通道序 X=roll, Y=pitch, Z=yaw（CutsceneProvider 同款）
        for ch, v in zip(channels[0:3], kloc):
            ch.add_key(unreal.FrameNumber(f), float(v))
        for ch, v in zip(channels[3:6], (krot[2], krot[0], krot[1])):
            ch.add_key(unreal.FrameNumber(f), float(v))


def _verify_sequence(seq, ep):
    """构建后读回校验（对齐 cutscene_agent「get_sequence_content 即真相」）：
    绑定数/切镜段回读 + 重复段与覆盖空洞检测，异常即 fail（宪法 V）。"""
    import unreal
    from ue import common as ue_common
    n_bindings = len(ue_common.SEQX.get_bindings(seq))
    cuts = []
    for track in ue_common.SEQX.find_tracks_by_type(
            seq, unreal.MovieSceneCameraCutTrack):
        for s in ue_common.TRKX.get_sections(track):
            try:
                cuts.append((s.get_start_frame(), s.get_end_frame()))
            except Exception:
                pass
    dupes = len(cuts) != len(set(cuts))
    ordered = sorted(cuts)
    gaps = [(p[1], n[0]) for p, n in zip(ordered, ordered[1:]) if n[0] > p[1]]
    unreal.log("[EpisodeVerify] %s: bindings=%d cuts=%d dupes=%s gaps=%s"
               % (ep["episode_id"], n_bindings, len(cuts), dupes, gaps or 0))
    if dupes or gaps:
        raise RuntimeError("切镜轨读回校验失败: dupes=%s gaps=%s" % (dupes, gaps))
    if not cuts:
        raise RuntimeError("切镜轨读回校验失败: 未发现 CameraCut 段")


def _spawn_and_bind(seq, actor_cls, configure):
    """生成关卡临时 Actor → configure(actor) → 按实例入序列 → 销毁临时实例。

    5.8 的 add_spawnable_from_class 拿不到模板对象，实例绑定是
    spawnable.py 的成熟路径；Spawnable 自带副本，关卡不留垃圾。
    """
    import unreal
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        actor_cls, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    if actor is None:
        raise RuntimeError("关卡临时 Actor 生成失败: %s" % actor_cls)
    configure(actor)
    binding = seq.add_spawnable_from_instance(actor)
    if binding is None:
        raise RuntimeError("spawnable 绑定失败: %s" % actor_cls)
    try:
        actor.destroy_actor()
    except Exception:
        pass
    return binding


def _bind_camera(seq, cam):
    """相机 Spawnable：loc/rot/fov 全部来自契约，已过创作层几何校验。"""
    import unreal

    def configure(a):
        # UE Python 位置参数顺序是 (roll, pitch, yaw)，契约是 (pitch, yaw, roll)
        a.set_actor_location_and_rotation(
            unreal.Vector(*cam["loc"]),
            unreal.Rotator(roll=float(cam["rot"][2]),
                           pitch=float(cam["rot"][0]),
                           yaw=float(cam["rot"][1])), False, False)
        comp = a.get_cine_camera_component()
        # 对齐 CutsceneProvider add_camera：关掉自动对焦，防焦点漂移
        comp.focus_settings.focus_method = unreal.CameraFocusMethod.DISABLE
        try:
            comp.set_editor_property("horizontal_fov_override", float(cam["fov"]))
        except Exception:
            # 5.8 的 CineCameraComponent 可能不暴露 horizontal_fov_override，
            # 回退到 CameraComponent 基类属性
            comp.set_editor_property("field_of_view", float(cam["fov"]))

    return _spawn_and_bind(seq, unreal.CineCameraActor, configure)


def _bind_actor(seq, actor):
    """角色 Spawnable（SkeletalMeshActor + mesh 赋值，按实例绑定）。"""
    import unreal

    def configure(a):
        mesh = unreal.EditorAssetLibrary.load_asset(actor["asset"])
        comps = a.get_components_by_class(unreal.SkeletalMeshComponent)
        if not comps:
            raise RuntimeError("SkeletalMeshActor 缺少 SkeletalMeshComponent")
        comps[0].set_editor_property("skeletal_mesh_asset", mesh)
        # baked 互动（017-C）按 label 解析目标：spawn 的 Actor 用 asset 名
        basename = actor["asset"].rstrip("/").split("/")[-1]
        a.set_actor_label(basename)

    return _spawn_and_bind(seq, unreal.SkeletalMeshActor, configure)


def _write_anim_track(seq, binding, actor, shot, fps):
    """动画轨：绑定 anim 资产，区间 = [cut_start, cut_end)。

    已知坑：Control Rig 轨会覆盖动画关键帧——本解释器不生成 Control Rig
    轨；若上游 spawnable 模板带该轨，装配侧须 Mute（plan.md 记录）。
    """
    import unreal
    anim = unreal.EditorAssetLibrary.load_asset(actor["anim"])
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    sec = track.add_section()
    sec.set_range(shot["cut_start"], shot["cut_end"])
    # 5.8 的 Animation 属性受保护：经 params 结构体赋值（CutsceneProvider 同款）
    params = sec.get_editor_property("params")
    params.animation = anim
    sec.set_editor_property("params", params)
    # 动画时长贴近镜头时长（对齐 cutscene_agent Phase 5）：短于 cut 区间 = 尾帧冻结
    try:
        play_len = anim.get_editor_property("play_length")
        want = (shot["cut_end"] - shot["cut_start"]) / float(fps)
        if play_len and play_len < want:
            unreal.log("[EpisodeBuild] WARN shot %s: anim play_length=%.2fs "
                       "短于 cut 区间 %.2fs，尾段将冻结"
                       % (shot["shot_id"], play_len, want))
    except Exception:
        pass


def _write_transform_track(seq, binding, actor, shot):
    """变换轨：root_motion=true 跳过（位移翻倍防护），只 WARN 不静默叠加。"""
    import unreal
    if actor.get("root_motion"):
        unreal.log("[EpisodeBuild] WARN shot %s: root_motion=true，跳过变换轨"
                   % shot["shot_id"])
        return
    keys = actor.get("transform_keys") or []
    if not keys:
        return
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    sec = track.add_section()
    sec.set_range(shot["cut_start"], shot["cut_end"])
    channels = sec.get_all_channels()  # [loc_x, loc_y, loc_z, roll, pitch, yaw, ...]
    for k in keys:
        # 契约 rot=(pitch,yaw,roll)；通道序 X=roll, Y=pitch, Z=yaw（CutsceneProvider 同款）
        krot = (k["rot"][2], k["rot"][0], k["rot"][1])
        for ch, v in zip(channels[0:3], k["loc"]):
            ch.add_key(unreal.FrameNumber(k["frame"]), float(v))
        for ch, v in zip(channels[3:6], krot):
            ch.add_key(unreal.FrameNumber(k["frame"]), float(v))


def _write_event_track(seq, shot):
    """互动轨（L2 事件轨）：按 interactions 帧号打点。

    L3（trigger_event / physics_impulse）构建期只登记到条目参数，
    运行期由蓝图/总控消费——UE 只发信号不写死逻辑。
    5.8 的事件轨 section API 受限（add_section 需挂接的序列环境）：
    多变体尝试，失败则显性 WARN 并仅登记映射表，不假成功（宪法 V）。
    """
    import unreal
    entries_desc = ["%s@%s" % (it.get("type"), it.get("frame"))
                    for it in shot.get("interactions") or []]
    try:
        track = seq.add_track(unreal.MovieSceneEventTrack)
        sec = track.add_section()
        if sec is None:
            raise RuntimeError("event section 为 None")
        sec.set_range(shot["cut_start"], shot["cut_end"])
        for it in shot.get("interactions") or []:
            payload = json.dumps(it.get("payload") or {}, ensure_ascii=False)
            name = str(it.get("event") or it.get("type"))
            try:
                sec.add_key(unreal.FrameNumber(it["frame"]), name, payload)
            except Exception:
                sec.add_key(unreal.FrameNumber(it["frame"]), name)
        unreal.log("[EpisodeBuild] shot %s: 事件轨写入 %s"
                   % (shot["shot_id"], entries_desc))
    except Exception as exc:
        unreal.log("[EpisodeBuild] WARN shot %s: 事件轨 5.8 API 受限(%r)，"
                   "interactions 仅登记映射表待运行期消费: %s"
                   % (shot["shot_id"], exc, entries_desc))


def _write_camera_cut(seq, cam_binding, start, end, clear=True):
    """写一段 Camera Cut section（start 含、end 排他）。

    复用 ue/common.py add_camera_cut_section（两管线共用原语，
    幂等重建 + binding id 回读），保证契约口径（排他末帧）单一。
    """
    from ue import common as ue_common
    ue_common.add_camera_cut_section(seq, cam_binding, start, end, clear=clear)


def main():
    ep = load_episode()
    build(ep)


if __name__ == "__main__":
    main()
