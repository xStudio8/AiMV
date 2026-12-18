# -*- coding: utf-8 -*-
"""诊断 FirstSound：角色是否在关卡里、相机变换、CameraCut 绑定。"""
import unreal

MARK = '===ACOM_FSDIAG==='
def log(s): print(MARK + ' ' + str(s))

# 加载关卡
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

log('--- 关卡 actor 检查 ---')
actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
log('actor总数=' + str(len(actors)))
for a in actors:
    label = a.get_actor_label()
    if 'SourMiku' in label or label.startswith('FS_Cam'):
        loc = a.get_actor_location()
        rot = a.get_actor_rotation()
        cls = a.get_class().get_name()
        extra = ''
        if isinstance(a, unreal.SkeletalMeshActor):
            comp = a.get_editor_property('skeletal_mesh_component')
            mesh = None
            try: mesh = comp.get_editor_property('skeletal_mesh_asset')
            except Exception:
                try: mesh = comp.get_editor_property('skeletal_mesh')
                except Exception: pass
            extra = ' MESH=' + (mesh.get_name() if mesh else 'NONE')
            extra += ' hidden=' + str(a.is_hidden_ed()) + ' vis=' + str(a.get_editor_property('hidden'))
        log(label + ' cls=' + cls + ' loc=(' + str(round(loc.x)) + ',' + str(round(loc.y)) + ',' + str(round(loc.z)) + ')' +
            ' rot=(p' + str(round(rot.pitch)) + ',y' + str(round(rot.yaw)) + ')' + extra)

log('--- 序列 CameraCut 检查 ---')
seq = unreal.EditorAssetLibrary.load_asset('/Game/MV/FirstSound/Sequences/FIRST_Master')
if seq:
    SEQX = unreal.MovieSceneSequenceExtensions
    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    log('cut轨数=' + str(len(cuts)))
    for ct in cuts:
        secs = ct.get_sections()
        log('cut section数=' + str(len(secs)))
        for s in secs:
            try:
                b = s.get_camera_binding_id()
                log('  sec binding guid=' + str(b.get_editor_property('guid')))
            except Exception as e:
                log('  sec binding err ' + str(e))
    log('--- 序列 bindings ---')
    for b in SEQX.get_bindings(seq):
        nm = str(b.get_name())
        if 'Cam' in nm or 'SourMiku' in nm:
            log('  binding ' + nm + ' id=' + str(b.get_editor_property('binding_id')))
log('DONE')
