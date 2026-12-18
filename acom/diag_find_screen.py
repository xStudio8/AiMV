# -*- coding: utf-8 -*-
"""定位 MV_Stage 里舞台中央的白色屏幕 Actor，并探测可用媒体资产。"""
import unreal

MARK = '===ACOM_SCREEN==='
def log(s): print(MARK + ' ' + str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

log('--- 屏幕候选 Actor（名字含 screen/media/plate/display/monitor/TV 或位于舞台后方 y>200）---')
actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
for a in actors:
    label = a.get_actor_label()
    loc = a.get_actor_location()
    cls = a.get_class().get_name()
    kw = any(k in label.lower() for k in ('screen', 'media', 'plate', 'display', 'monitor', 'tv', 'led', 'canvas', 'screen'))
    pos = loc.y > 200 and abs(loc.x) < 300 and 50 < loc.z < 500
    if kw or pos:
        log('%s | %s | loc=(%.0f,%.0f,%.0f)' % (label, cls, loc.x, loc.y, loc.z))
        # 尝试读材质
        for comp_name in ('static_mesh_component', 'skeletal_mesh_component'):
            try:
                comp = a.get_editor_property(comp_name)
                mats = comp.get_editor_property('override_materials')
                if mats:
                    log('   mats=' + str([m.get_name() if m else 'None' for m in mats][:4]))
                sm = comp.get_editor_property('static_mesh')
                if sm:
                    log('   mesh=' + sm.get_name())
            except Exception:
                pass

log('--- 媒体资产探测 ---')
# MediaPlayer / MediaTexture
for cls, tag in ((unreal.MediaPlayer, 'MediaPlayer'), (unreal.MediaTexture, 'MediaTexture')):
    try:
        assets = unreal.EditorAssetLibrary.list_assets('/Game', recursive=True)
        cnt = 0
        for ap in assets:
            if '/Media/' in ap or 'Media' in ap:
                cnt += 1
                if cnt <= 20:
                    log(tag + ': ' + ap)
        log(tag + ' total media-named assets=' + str(cnt))
    except Exception as e:
        log(tag + ' err ' + str(e))

log('--- 视频源文件 ---')
import os
for d in (r'D:\Assets\mv\pro', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.pardir, 'Content', 'MV', 'Music'), r'D:\Assets\mv'):
    try:
        for f in os.listdir(d):
            if f.lower().endswith(('.mp4', '.mov', '.avi', '.mkv', '.webm')):
                log('VIDEO ' + os.path.join(d, f))
    except Exception:
        pass
log('DONE')
