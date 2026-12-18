# -*- coding: utf-8 -*-
"""读 3 盏灯状态（只读）+ 把 VideoBundle_UDE 赋给 VirtualSetMediaInput3 + 保存。"""
import unreal

MARK = '===ACOM_AS==='
def log(s): print(MARK + ' ' + str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
log('level loaded')

# 1) 只读灯光状态
all_actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
for a in all_actors:
    lb = a.get_actor_label()
    if lb.startswith('FS_Light_'):
        loc = a.get_actor_location()
        rot = a.get_actor_rotation()
        msg = '%s loc=(%.0f,%.0f,%.0f) rot=(p%.0f,y%.0f)' % (lb, loc.x, loc.y, loc.z, rot.pitch, rot.yaw)
        comp = a.get_root_component()
        try:
            msg += ' intensity=%.0f' % comp.get_editor_property('intensity')
        except Exception:
            pass
        try:
            msg += ' visible=%s' % comp.get_editor_property('visible')
        except Exception:
            pass
        log(msg)

# 2) Input3 赋 VideoBundle_UDE
mb = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_UDE')
log('VideoBundle_UDE loaded=' + str(mb is not None))
assigned = False
for a in all_actors:
    if a.get_actor_label() == 'VirtualSetMediaInput3':
        bundle_props = []
        for p in dir(a):
            if 'bundle' in p.lower():
                try:
                    v = a.get_editor_property(p)
                    bundle_props.append((p, v))
                except Exception:
                    pass
        for p, v in bundle_props:
            log('  prop ' + p + ' current=' + (v.get_name() if v else 'None'))
        for p, v in bundle_props:
            if v is not None and mb is not None and v.get_name() == 'VideoBundle_UDE':
                log('  already assigned, skip')
                assigned = True
                break
            try:
                a.set_editor_property(p, mb)
                log('  ASSIGNED ' + p + ' -> VideoBundle_UDE')
                assigned = True
                break
            except Exception as e:
                log('  set err ' + p + ': ' + str(e)[:70])
        break
log('assigned=' + str(assigned))

sub.save_current_level()
log('saved level')
log('DONE')
