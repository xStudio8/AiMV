# -*- coding: utf-8 -*-
"""FirstSound MV 制作脚本（SourMiku + 最初的声音）。

基于 mv_pipeline_native.py 的成熟逻辑，填入真实资产，做成多机位分镜版。
创建内容：主序列 + 角色绑定 + 全曲舞蹈动画 + 音乐轨 + 8 机位 CameraCut 分镜。

幂等：可重复运行（清旧轨重建）。
运行（无头 UE）：
  UnrealEditor-Cmd.exe <uproject> -ExecCmds="py exec(open(...).read()); quit" ...
"""
import traceback
import math
import unreal
import mv_log

# ============ 配置 ============
CFG = {
    "MV_NAME": "FirstSound",
    "STAGE_MAP": "/Game/MV/Maps/MV_Stage",
    "MASTER_SEQ": "/Game/MV/FirstSound/Sequences/FIRST_Master",
    "CHAR_MESH": "/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516",
    "DANCE_ANIM": "/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim",
    "MUSIC": "/Game/MV/Music/最初的声音音频",
    "FPS": 30,
    "ACTOR_LABEL": "SourMiku_Dancer",
    "CAM_LABEL_PREFIX": "FS_Cam_",
}
# 8 机位分镜：按全曲比例分配，每个机位不同位置/焦距，营造电影感
# (起始比例, 结束比例, 位置XYZ, 焦距mm, 注视高度Z)
# 相机朝向自动计算对准角色(原点,注视高度)，避免手工角度算错拍空。
SHOTS = [
    (0.00, 0.12, (350, -420, 175), 50, 100),   # 开场中景
    (0.12, 0.25, (0, -520, 160),   35, 95),    # 正面全身
    (0.25, 0.38, (-380, -300, 190), 65, 110),  # 侧逆光特写
    (0.38, 0.50, (280, 320, 210),  45, 100),   # 背面环绕
    (0.50, 0.62, (120, -280, 120), 85, 130),   # 近景脸部
    (0.62, 0.75, (-200, -450, 240), 40, 90),   # 高机位俯拍
    (0.75, 0.88, (420, -180, 165), 55, 100),   # 低机位仰拍
    (0.88, 1.00, (0, -600, 180),   30, 95),    # 收尾远景
]
# ==============================

MARK = '===ACOM_FS_BUILD==='
DETAIL = []
RESULTS = []
SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions


def log(msg):
    s = str(msg)
    DETAIL.append(s)
    print(MARK + ' ' + s)


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            try:
                r = fn(*a, **kw)
                RESULTS.append((name, True))
                return r
            except Exception:
                log('STEP FAILED: ' + name)
                log(traceback.format_exc().replace('\n', ' | '))
                RESULTS.append((name, False))
                return None
        return wrapped
    return deco


def set_range(sec, start, end):
    try:
        unreal.MovieSceneSectionExtensions.set_range(sec, int(start), int(end))
        return True
    except Exception:
        try:
            sec.set_start_frame(int(start)); sec.set_end_frame(int(end)); return True
        except Exception:
            return False


def get_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def load_level(path):
    sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    try: return sub.load_level(path)
    except Exception: return unreal.EditorLevelLibrary.load_level(path)


@step('verify assets')
def verify(cfg):
    for k in ('STAGE_MAP', 'CHAR_MESH', 'DANCE_ANIM', 'MUSIC'):
        if not unreal.EditorAssetLibrary.does_asset_exist(cfg[k]):
            raise RuntimeError('missing ' + k + '=' + cfg[k])
    log('all assets present')


@step('load stage')
def stage(cfg):
    if not load_level(cfg['STAGE_MAP']):
        raise RuntimeError('load stage failed')
    log('loaded ' + cfg['STAGE_MAP'])


@step('spawn character')
def spawn_char(cfg):
    world = get_world()
    actor = None
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == cfg['ACTOR_LABEL']:
            actor = a; break
    if not actor:
        mesh = unreal.EditorAssetLibrary.load_asset(cfg['CHAR_MESH'])
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.SkeletalMeshActor, unreal.Vector(0, 0, 0), unreal.Rotator())
        comp = actor.get_editor_property('skeletal_mesh_component')
        for prop in ('skeletal_mesh_asset', 'skeletal_mesh'):
            try:
                comp.set_editor_property(prop, mesh); break
            except Exception:
                continue
        actor.set_actor_label(cfg['ACTOR_LABEL'])
        log('spawned SourMiku')
    else:
        log('reuse SourMiku')
    return actor


@step('create master sequence')
def master(cfg):
    p = cfg['MASTER_SEQ']
    if unreal.EditorAssetLibrary.does_asset_exist(p):
        seq = unreal.EditorAssetLibrary.load_asset(p)
        log('reuse master')
    else:
        d = p.rsplit('/', 1)[0]; name = p.rsplit('/', 1)[-1]
        unreal.EditorAssetLibrary.make_directory(d)
        seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, d, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
        log('created master')
    SEQX.set_display_rate(seq, unreal.FrameRate(cfg['FPS'], 1))
    return seq


@step('align length to music')
def align(cfg, seq):
    snd = unreal.EditorAssetLibrary.load_asset(cfg['MUSIC'])
    dur = float(snd.get_editor_property('duration'))
    frames = int(round(dur * cfg['FPS']))
    SEQX.set_playback_start(seq, 0)
    SEQX.set_playback_end(seq, frames)
    SEQX.set_display_rate(seq, unreal.FrameRate(cfg['FPS'], 1))
    cfg['_TOTAL_FRAMES'] = frames
    log('length = %d frames (%.2fs @%dfps)' % (frames, dur, cfg['FPS']))
    return frames


@step('bind music track')
def music(cfg, seq):
    # 清旧音轨（API: seq.get_master_tracks()）
    try:
        old_tracks = list(seq.get_master_tracks())
    except Exception:
        old_tracks = []
    for t in old_tracks:
        if isinstance(t, unreal.MovieSceneAudioTrack):
            try:
                SEQX.remove_track(seq, t)
            except Exception:
                pass
    tr = SEQX.add_track(seq, unreal.MovieSceneAudioTrack)
    sec = TRKX.add_section(tr)
    set_range(sec, 0, cfg['_TOTAL_FRAMES'])
    snd = unreal.EditorAssetLibrary.load_asset(cfg['MUSIC'])
    ok = False
    for prop in ('sound', 'sound_asset'):
        try:
            sec.set_editor_property(prop, snd); ok = True; break
        except Exception:
            continue
    # 备选: sound_wave 子结构
    if not ok:
        try:
            p = sec.get_editor_property('params')
            p.set_editor_property('sound', snd)
            sec.set_editor_property('params', p); ok = True
        except Exception as e:
            log('music param err ' + str(e))
    log('music track attached=%s frames 0-%d' % (ok, cfg['_TOTAL_FRAMES']))


@step('bind character + dance')
def dance(cfg, seq, actor):
    binding = None
    for b in SEQX.get_bindings(seq):
        if b.get_name() == cfg['ACTOR_LABEL']:
            binding = b; break
    if not binding:
        binding = SEQX.add_possessable(seq, actor)
        try: binding.set_name(cfg['ACTOR_LABEL'])
        except Exception: pass
    for t in list(binding.get_tracks()):
        if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
            binding.remove_track(t)
    anim = unreal.EditorAssetLibrary.load_asset(cfg['DANCE_ANIM'])
    tr = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    sec = tr.add_section()
    set_range(sec, 0, cfg['_TOTAL_FRAMES'])
    params = sec.get_editor_property('params')
    params.set_editor_property('animation', anim)
    sec.set_editor_property('params', params)
    chk = sec.get_editor_property('params').get_editor_property('animation')
    ok = chk is not None
    log('dance attached=%s frames 0-%d' % (ok, cfg['_TOTAL_FRAMES']))
    if not ok:
        raise RuntimeError('dance attach failed')


@step('setup 8-shot camera cut')
def cameras(cfg, seq):
    world = get_world()
    # 清旧相机绑定与 cut 轨
    cut_tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    if cut_tracks:
        for s in list(TRKX.get_sections(cut_tracks[0])):
            TRKX.remove_section(cut_tracks[0], s)
    cut = cut_tracks[0] if cut_tracks else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)

    cam_bindings = []
    total = cfg['_TOTAL_FRAMES']
    for i, (p0, p1, loc, focal, look_z) in enumerate(SHOTS):
        label = cfg['CAM_LABEL_PREFIX'] + '%02d' % (i + 1)
        # 自动计算朝向：从相机位置对准角色(原点, look_z 高度)
        dx = 0.0 - loc[0]
        dy = 0.0 - loc[1]
        dz = float(look_z) - loc[2]
        yaw = math.degrees(math.atan2(dy, dx))
        horiz = math.sqrt(dx * dx + dy * dy)
        pitch = math.degrees(math.atan2(dz, horiz))
        log('shot %d %s loc=%s yaw=%.1f pitch=%.1f focal=%d'
            % (i + 1, label, loc, yaw, pitch, focal))
        cam = None
        for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.CineCameraActor):
            if a.get_actor_label() == label:
                cam = a; break
        # unreal.Rotator 构造顺序是 (roll, pitch, yaw)
        rot = unreal.Rotator(0.0, pitch, yaw)
        if not cam:
            cam = unreal.EditorLevelLibrary.spawn_actor_from_class(
                unreal.CineCameraActor, unreal.Vector(*loc), rot)
            cam.set_actor_label(label)
        else:
            cam.set_actor_location(unreal.Vector(*loc), False, False)
            cam.set_actor_rotation(rot, False)
        # 设置焦距
        try:
            cc = cam.get_editor_property('camera_component')
            cc.set_editor_property('current_focal_length', float(focal))
        except Exception:
            pass
        # 绑定
        b = None
        for bb in SEQX.get_bindings(seq):
            if bb.get_name() == label:
                b = bb; break
        if not b:
            b = SEQX.add_possessable(seq, cam)
            try: b.set_name(label)
            except Exception: pass
        cam_bindings.append((b, int(p0 * total), int(p1 * total)))

    # 重建 camera cut sections
    for b, s0, s1 in cam_bindings:
        sec = cut.add_section()
        set_range(sec, s0, s1 if s1 > s0 else s0 + 1)
        try:
            oid = unreal.MovieSceneObjectBindingID()
            oid.set_editor_property('guid', b.get_editor_property('binding_id'))
            sec.set_camera_binding_id(oid)
        except Exception:
            try:
                sec.set_camera_binding_id(b.get_editor_property('binding_id'))
            except Exception:
                log('WARN camera binding failed for ' + str(b.get_name()))
    log('camera cut: %d shots created' % len(cam_bindings))


@step('save')
def save(cfg, seq):
    unreal.EditorAssetLibrary.save_asset(cfg['MASTER_SEQ'], only_if_is_dirty=False)
    sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    try: sub.save_current_level()
    except Exception: unreal.EditorLevelLibrary.save_current_level()
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log('saved sequence + level')


def main():
    log('=' * 50)
    log('FirstSound MV build start')
    verify(CFG)
    stage(CFG)
    actor = spawn_char(CFG)
    seq = master(CFG)
    align(CFG, seq)
    music(CFG, seq)
    dance(CFG, seq, actor)
    cameras(CFG, seq)
    save(CFG, seq)
    log('-' * 50)
    for n, ok in RESULTS:
        log(('[OK] ' if ok else '[ERR] ') + n)
    bad = [n for n, ok in RESULTS if not ok]
    log('RESULT: ' + ('DONE' if not bad else 'PARTIAL ' + str(bad)))
    log('DONE')
    mv_log.write_text('ACOM_FS_BUILD_result.txt', DETAIL)


main()
