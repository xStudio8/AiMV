# -*- coding: utf-8 -*-
"""只读：检查当前相机位置 vs build_fs_v2.py 默认值，判断是否已被人工调整。"""
import unreal

MARK = '===ACOM_CC==='
def log(s): print(MARK + ' ' + str(s))

# build_fs_v2.py 默认机位
DEFAULTS = [
    (350, -420, 175), (0, -520, 160), (-380, -300, 190), (280, 320, 210),
    (120, -280, 120), (-200, -450, 240), (420, -180, 165), (0, -600, 180),
]
DANCER_DEFAULT = (155, 250, 0)

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

cams = {}
dancer_loc = None
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    lb = a.get_actor_label()
    if lb.startswith('FS_Cam_'):
        try:
            idx = int(lb.split('_')[-1]) - 1
            loc = a.get_actor_location()
            cams[idx] = (loc.x, loc.y, loc.z)
        except Exception:
            pass
    if lb == 'SourMiku_Dancer':
        loc = a.get_actor_location()
        dancer_loc = (loc.x, loc.y, loc.z)

log('=== 相机位置对比（当前 vs 脚本默认）===')
changed = 0
for i in range(8):
    cur = cams.get(i)
    d = DEFAULTS[i]
    if cur:
        diff = sum(abs(cur[j]-d[j]) for j in range(3))
        flag = 'CHANGED' if diff > 5 else 'default'
        if diff > 5:
            changed += 1
        log('Cam%d cur=(%.0f,%.0f,%.0f) default=%s diff=%.0f %s'
            % (i+1, cur[0],cur[1],cur[2], d, diff, flag))
    else:
        log('Cam%d NOT FOUND' % (i+1))
log('changed_cameras=%d' % changed)

if dancer_loc:
    diff = sum(abs(dancer_loc[j]-DANCER_DEFAULT[j]) for j in range(3))
    log('Dancer cur=(%.0f,%.0f,%.0f) default=%s diff=%.0f %s'
        % (dancer_loc[0],dancer_loc[1],dancer_loc[2], DANCER_DEFAULT, diff,
           'CHANGED' if diff > 5 else 'default'))
log('DONE')
