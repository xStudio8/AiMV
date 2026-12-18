# -*- coding: utf-8 -*-
"""对比 Input1/2/3 的所有媒体相关属性，找出真正控制视频墙的属性。"""
import unreal

MARK = '===ACOM_CI==='
def log(s): print(MARK + ' ' + str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

def fmt(v):
    try:
        return v.export_text()
    except Exception:
        if hasattr(v, 'get_name'):
            return 'OBJ:' + v.get_name()
        return str(v)[:80]

actors = {}
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    lb = a.get_actor_label()
    if lb.startswith('VirtualSetMediaInput'):
        actors[lb] = a
log('found inputs: ' + str(sorted(actors.keys())))

for lb in sorted(actors.keys()):
    a = actors[lb]
    log('--- ' + lb + ' ---')
    # 所有可读属性里含 bundle/media/content/guid 的
    for p in sorted(dir(a)):
        pl = p.lower()
        if any(k in pl for k in ('bundle', 'media', 'content', 'guid', 'plate', 'video')):
            try:
                v = a.get_editor_property(p)
                if v is not None:
                    log('  %s = %s' % (p, fmt(v)))
            except Exception:
                pass
log('DONE')
