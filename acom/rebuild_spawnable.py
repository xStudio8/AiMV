# -*- coding: utf-8 -*-
"""把 FIRST_Master 的相机/角色绑定从 possessable 改为 spawnable（-game MRQ 可靠）。
重建 8 段 CameraCut + 角色舞蹈轨。不依赖关卡 Actor 解析。"""
import unreal

MARK = '===ACOM_SP==='
def log(s): print(MARK + ' ' + str(s))

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
FPS = 30
# (start,end,x,y,z,focal,look_z) 与 build_firstsound_mv.py 一致
SHOTS = [
    (0.00, 0.12, 350, -420, 175, 50, 100),
    (0.12, 0.25, 0, -520, 160, 35, 95),
    (0.25, 0.38, -380, -300, 190, 65, 110),
    (0.38, 0.50, 280, 320, 210, 45, 100),
    (0.50, 0.62, 120, -280, 120, 85, 130),
    (0.62, 0.75, -200, -450, 240, 40, 90),
    (0.75, 0.88, 420, -180, 165, 55, 100),
    (0.88, 1.00, 0, -600, 180, 30, 95),
]

def set_range(sec, s, e):
    try:
        unreal.MovieSceneSectionExtensions.set_range(sec, int(s), int(e))
    except Exception:
        sec.set_start_frame(int(s)); sec.set_end_frame(int(e))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

cams = {}
dancer = None
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.CineCameraActor):
    lb = a.get_actor_label()
    if lb.startswith('FS_Cam_'):
        cams[lb] = a
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.SkeletalMeshActor):
    if a.get_actor_label() == 'SourMiku_Dancer':
        dancer = a
log('found cams=%d dancer=%s' % (len(cams), dancer is not None))

seq = unreal.EditorAssetLibrary.load_asset('/Game/MV/FirstSound/Sequences/FIRST_Master')
snd = unreal.EditorAssetLibrary.load_asset('/Game/MV/Music/最初的声音音频')
total = int(round(float(snd.get_editor_property('duration')) * FPS))
log('total frames=%d' % total)

# 1) 相机 spawnable 绑定
newb = {}
for i in range(1, 9):
    nm = 'FS_Cam_%02d' % i
    cam = cams.get(nm)
    if not cam:
        log('MISS ' + nm); continue
    sb = SEQX.add_spawnable_from_instance(seq, cam)
    g = sb.get_editor_property('binding_id')
    newb[nm] = g
    log('spawnable %s guid=%s' % (nm, str(g)[:20]))

# 2) 角色 spawnable + 舞蹈轨
anim = None
dsb = None
if dancer:
    dsb = SEQX.add_spawnable_from_instance(seq, dancer)
    anim = unreal.EditorAssetLibrary.load_asset('/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim')
    tr = dsb.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    sec = tr.add_section()
    set_range(sec, 0, total)
    params = sec.get_editor_property('params')
    params.set_editor_property('animation', anim)
    sec.set_editor_property('params', params)
    chk = sec.get_editor_property('params').get_editor_property('animation')
    log('dance track on spawnable anim=%s' % (chk is not None))

# 3) 重建 CameraCut sections
cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
cut = cuts[0]
for s in list(TRKX.get_sections(cut)):
    TRKX.remove_section(cut, s)
ok_cnt = 0
for i, (p0, p1, x, y, z, focal, lz) in enumerate(SHOTS):
    nm = 'FS_Cam_%02d' % (i + 1)
    if nm not in newb:
        continue
    s0 = int(p0 * total); s1 = int(p1 * total)
    sec = cut.add_section()
    set_range(sec, s0, s1)
    oid = unreal.MovieSceneObjectBindingID()
    oid.set_editor_property('guid', newb[nm])
    sec.set_camera_binding_id(oid)
    back = sec.get_camera_binding_id()
    try:
        bt = back.export_text()
        ot = oid.export_text()
        same = (bt == ot)
    except Exception:
        bt, ot, same = '?', '?', False
    log('cut sec%d %s range=%d-%d textmatch=%s' % (i + 1, nm, s0, s1, same))
    if same:
        ok_cnt += 1
log('CUT_TEXT_MATCH=%d/8' % ok_cnt)

unreal.EditorAssetLibrary.save_asset('/Game/MV/FirstSound/Sequences/FIRST_Master', only_if_is_dirty=False)
log('saved')
log('DONE')
