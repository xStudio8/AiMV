# -*- coding: utf-8 -*-
"""只读：从磁盘加载 MV_Stage，确认手工视频设置是否已保存。"""
import unreal

MARK = '===ACOM_STATE==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

log('--- VirtualSetMediaInput* 磁盘状态 ---')
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    label = a.get_actor_label()
    if label.startswith('VirtualSetMediaInput') and 'Camera' not in label:
        # 读媒体包属性（各种可能名字）
        vals = []
        for prop in ('media_bundle', 'MediaBundle', 'media_bundle_asset', 'video_bundle'):
            try:
                v = a.get_editor_property(prop)
                vals.append(prop + '=' + (v.get_name() if v else 'None'))
            except Exception:
                pass
        # 尝试反射
        if not vals:
            try:
                props = [p for p in dir(a) if 'media' in p.lower() or 'bundle' in p.lower() or 'plate' in p.lower()]
                vals.append('reflected=' + str(props[:15]))
            except Exception:
                pass
        log(label + ': ' + ' | '.join(vals))

log('--- 新创建的媒体资产 ---')
aps = unreal.EditorAssetLibrary.list_assets('/Game', recursive=True)
for ap in aps:
    low = ap.lower()
    if any(k in low for k in ('ude', 'dance', 'ms_', 'mediabundle', 'videobundle_03')):
        if '/Game/VirtualSet/Media/VideoBundle_0' in ap:
            continue
        log('  ' + ap)

log('--- FIRST_Master 相机朝向(磁盘) ---')
seq = unreal.EditorAssetLibrary.load_asset('/Game/MV/FirstSound/Sequences/FIRST_Master')
if seq:
    SEQX = unreal.MovieSceneSequenceExtensions
    for b in SEQX.get_bindings(seq):
        if 'FS_Cam_0' in str(b.get_name()):
            obj = b.get_bound_object()
            if obj:
                r = obj.get_actor_rotation()
                log('  ' + str(b.get_name()) + ' rot=(p%.0f,y%.0f)' % (r.pitch, r.yaw))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_saved_state_result.txt", _L)
except Exception:
    pass
