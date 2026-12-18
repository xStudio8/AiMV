# -*- coding: utf-8 -*-
"""FirstSound MV v2 全量重建（干净资产）：
- 删除旧 FIRST_Master，重建（清掉 possessable/spawnable 重复绑定堆积）
- 角色移到演播室中轴 (155,250,0)
- 舞蹈区加 3 盏舞台灯（主光/辅光/轮廓光）
- 相机全部 spawnable，对准新角色位，文本验证
- spawnable 角色 + 舞蹈轨
"""
import math
import unreal

MARK = '===ACOM_V2==='
def log(s): print(MARK + ' ' + str(s))

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
FPS = 30
SEQ_PATH = '/Game/MV/FirstSound/Sequences/FIRST_Master'
SEQ_DIR = '/Game/MV/FirstSound/Sequences'
DANCER_LOC = (155.0, 250.0, 0.0)
LOOK_AT = (155.0, 250.0, 100.0)
# (start,end,x,y,z,focal)
SHOTS = [
    (0.00, 0.12, 350, -420, 175, 50),
    (0.12, 0.25, 0, -520, 160, 35),
    (0.25, 0.38, -380, -300, 190, 65),
    (0.38, 0.50, 280, 320, 210, 45),
    (0.50, 0.62, 120, -280, 120, 85),
    (0.62, 0.75, -200, -450, 240, 40),
    (0.75, 0.88, 420, -180, 165, 55),
    (0.88, 1.00, 0, -600, 180, 30),
]

def set_range(sec, s, e):
    try:
        unreal.MovieSceneSectionExtensions.set_range(sec, int(s), int(e))
    except Exception:
        sec.set_start_frame(int(s)); sec.set_end_frame(int(e))

def aim(x, y, z, tx, ty, tz):
    dx, dy, dz = tx - x, ty - y, tz - z
    yaw = math.degrees(math.atan2(dy, dx))
    horiz = math.sqrt(dx * dx + dy * dy)
    pitch = math.degrees(math.atan2(dz, horiz))
    return unreal.Rotator(0.0, pitch, yaw)  # (roll, pitch, yaw)

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

# ---- 1) 移动角色到中轴 ----
dancer = None
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.SkeletalMeshActor):
    if a.get_actor_label() == 'SourMiku_Dancer':
        dancer = a
if dancer:
    dancer.set_actor_location(unreal.Vector(*DANCER_LOC), False, False)
    log('dancer moved to (%.0f,%.0f,%.0f)' % DANCER_LOC)
else:
    log('WARN dancer not found')

# ---- 2) 舞台灯 x3（暂跳过：无头模式触发病态编译，后续在 GUI 编辑器加） ----
log('lights skipped this run')

# ---- 3) 更新相机位置朝向 ----
cams = {}
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.CineCameraActor):
    lb = a.get_actor_label()
    if lb.startswith('FS_Cam_'):
        cams[lb] = a
for i, (p0, p1, x, y, z, focal) in enumerate(SHOTS):
    nm = 'FS_Cam_%02d' % (i + 1)
    cam = cams.get(nm)
    if not cam:
        log('MISS ' + nm); continue
    cam.set_actor_location(unreal.Vector(float(x), float(y), float(z)), False, False)
    cam.set_actor_rotation(aim(x, y, z, *LOOK_AT), False)
    try:
        cc = cam.get_editor_property('camera_component')
        cc.set_editor_property('current_focal_length', float(focal))
    except Exception:
        pass
log('cameras updated=%d' % len(cams))

# ---- 4) 重建序列（干净） ----
if unreal.EditorAssetLibrary.does_asset_exist(SEQ_PATH):
    unreal.EditorAssetLibrary.delete_asset(SEQ_PATH)
    log('deleted old master')
at = unreal.AssetToolsHelpers.get_asset_tools()
seq = at.create_asset('FIRST_Master', SEQ_DIR, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
snd = unreal.EditorAssetLibrary.load_asset('/Game/MV/Music/最初的声音音频')
total = int(round(float(snd.get_editor_property('duration')) * FPS))
SEQX.set_display_rate(seq, unreal.FrameRate(FPS, 1))
SEQX.set_playback_start(seq, 0)
SEQX.set_playback_end(seq, total)
log('new master, total=%d frames' % total)

# 音乐轨
mtr = SEQX.add_track(seq, unreal.MovieSceneAudioTrack)
msec = TRKX.add_section(mtr)
set_range(msec, 0, total)
try:
    msec.set_editor_property('sound', snd)
    log('music attached')
except Exception as e:
    log('music err ' + str(e)[:80])

# spawnable 相机绑定
guids = {}
for i in range(1, 9):
    nm = 'FS_Cam_%02d' % i
    cam = cams.get(nm)
    if not cam:
        continue
    sb = SEQX.add_spawnable_from_instance(seq, cam)
    guids[nm] = sb.get_editor_property('binding_id')

# spawnable 角色 + 舞蹈轨
if dancer:
    dsb = SEQX.add_spawnable_from_instance(seq, dancer)
    anim = unreal.EditorAssetLibrary.load_asset('/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim')
    dtr = dsb.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    dsec = dtr.add_section()
    set_range(dsec, 0, total)
    params = dsec.get_editor_property('params')
    params.set_editor_property('animation', anim)
    dsec.set_editor_property('params', params)
    chk = dsec.get_editor_property('params').get_editor_property('animation')
    log('dance on spawnable anim=%s' % (chk is not None))

# CameraCut 重建
cut = SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
ok_cnt = 0
for i, (p0, p1, x, y, z, focal) in enumerate(SHOTS):
    nm = 'FS_Cam_%02d' % (i + 1)
    if nm not in guids:
        continue
    sec = cut.add_section()
    set_range(sec, int(p0 * total), int(p1 * total))
    oid = unreal.MovieSceneObjectBindingID()
    oid.set_editor_property('guid', guids[nm])
    sec.set_camera_binding_id(oid)
    try:
        same = (sec.get_camera_binding_id().export_text() == oid.export_text())
    except Exception:
        same = False
    if same:
        ok_cnt += 1
log('CUT_TEXT_MATCH=%d/8' % ok_cnt)

# ---- 5) 保存 ----
unreal.EditorAssetLibrary.save_asset(SEQ_PATH, only_if_is_dirty=False)
sub.save_current_level()
log('saved seq + level')
log('DONE')
