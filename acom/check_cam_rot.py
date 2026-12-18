# -*- coding: utf-8 -*-
import unreal
MARK='===ACOM_CAMROT==='
def log(s): print(MARK+' '+str(s))
sub=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.CineCameraActor):
    lb=a.get_actor_label()
    if lb.startswith('FS_Cam_'):
        r=a.get_actor_rotation(); loc=a.get_actor_location()
        log('%s loc=(%.0f,%.0f) rot=(p%.1f,y%.1f)'%(lb,loc.x,loc.y,r.pitch,r.yaw))
log('DONE')
