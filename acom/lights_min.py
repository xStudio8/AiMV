# -*- coding: utf-8 -*-
"""舞蹈区补 3 盏聚光灯（最小属性写入版：只设强度+颜色）。"""
import math
import unreal

MARK = '===ACOM_LT==='
def log(s): print(MARK + ' ' + str(s))

def aim(x, y, z, tx, ty, tz):
    dx, dy, dz = tx - x, ty - y, tz - z
    yaw = math.degrees(math.atan2(dy, dx))
    horiz = math.sqrt(dx * dx + dy * dy)
    pitch = math.degrees(math.atan2(dz, horiz))
    return unreal.Rotator(0.0, pitch, yaw)

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
log('level loaded')

DANCER = (155.0, 250.0, 100.0)
LIGHTS = [
    ('FS_Light_Key', (155, 50, 450), 30000, (1.0, 0.92, 0.8)),
    ('FS_Light_Fill', (-250, 300, 380), 12000, (0.7, 0.85, 1.0)),
    ('FS_Light_Rim', (255, 600, 420), 20000, (1.0, 0.55, 0.9)),
]
all_actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
labels = {a.get_actor_label() for a in all_actors}

spawned = 0
for nm, loc, inten, col in LIGHTS:
    if nm in labels:
        log(nm + ' exists, skip')
        continue
    a = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SpotLight, unreal.Vector(*[float(v) for v in loc]),
        aim(loc[0], loc[1], loc[2], *DANCER))
    if not a:
        log('SPAWN FAIL ' + nm)
        continue
    a.set_actor_label(nm)
    spawned += 1
    log('spawned ' + nm + ' (默认参数, 不设属性以避开Lumen重建卡死)')

log('spawned_count=%d' % spawned)
sub.save_current_level()
log('saved level')
log('DONE')
