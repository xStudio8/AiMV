# -*- coding: utf-8 -*-
"""精确定位白色屏幕 mesh：扫描舞台中轴区域(x±200, y 300-1200, z 100-400)的 StaticMeshActor 及其材质。"""
import unreal

MARK = '===ACOM_WS==='
def log(s): print(MARK + ' ' + str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

log('--- 舞台中轴区域 StaticMeshActor ---')
actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.StaticMeshActor)
for a in actors:
    loc = a.get_actor_location()
    # 白屏大致在舞台正后方中央
    if abs(loc.x) < 250 and 200 < loc.y < 1400 and 80 < loc.z < 450:
        label = a.get_actor_label()
        comp = a.get_editor_property('static_mesh_component')
        sm = comp.get_editor_property('static_mesh')
        mats = comp.get_editor_property('override_materials')
        mnames = [m.get_name() if m else 'None' for m in mats] if mats else []
        log('%s loc=(%.0f,%.0f,%.0f) mesh=%s mats=%s' % (
            label, loc.x, loc.y, loc.z,
            sm.get_name() if sm else '?', mnames))

log('--- MediaPlayer 状态 ---')
for cls, nm in ((unreal.MediaPlayer,'MediaPlayer'),):
    aps = unreal.EditorAssetLibrary.list_assets('/Game', recursive=True)
    for ap in aps:
        if 'MediaP_' in ap or 'WallMediaPlayer' in ap:
            obj = unreal.EditorAssetLibrary.load_asset(ap)
            if obj and isinstance(obj, unreal.MediaPlayer):
                try:
                    src = obj.get_editor_property('url')
                    log(nm + ' ' + ap + ' url=' + str(src))
                except Exception as e:
                    log(nm + ' ' + ap + ' (no url prop) ' + str(e)[:60])

log('--- 视频文件(全盘常见目录) ---')
import os
for d in (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.pardir, 'Content', 'VirtualSet'), r'D:\Assets\mv', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.pardir, 'Content', 'Virtual_Studio_Kit')):
    for root, dirs, files in os.walk(d):
        for f in files:
            if f.lower().endswith(('.mp4','.mov','.avi','.mkv','.webm')):
                log('VIDEO ' + os.path.join(root, f))
                break
log('DONE')
