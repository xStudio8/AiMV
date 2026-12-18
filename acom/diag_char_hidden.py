# -*- coding: utf-8 -*-
"""诊断 SourMiku 为何渲染时不可见：hidden-in-game / bounds / mesh。"""
import unreal

MARK = '===ACOM_CH==='
def log(s): print(MARK + ' ' + str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.SkeletalMeshActor):
    lb = a.get_actor_label()
    if 'SourMiku' not in lb:
        continue
    log('=== ' + lb + ' ===')
    # 隐藏相关属性
    for prop in ('hidden', 'b_hidden', 'hidden_in_game', 'b_hidden_in_game', 'is_editor_only_actor'):
        try:
            log('  ' + prop + ' = ' + str(a.get_editor_property(prop)))
        except Exception:
            pass
    try:
        log('  is_hidden_ed() = ' + str(a.is_hidden_ed()))
    except Exception:
        pass
    try:
        log('  is_hidden() = ' + str(a.is_hidden()))
    except Exception:
        pass
    # 位置与包围盒
    loc = a.get_actor_location()
    try:
        origin, extent = a.get_actor_bounds(False)
        log('  bounds origin=(%.0f,%.0f,%.0f) extent=(%.0f,%.0f,%.0f)'
            % (origin.x, origin.y, origin.z, extent.x, extent.y, extent.z))
    except Exception as e:
        log('  bounds err ' + str(e)[:60])
    # mesh + 可见性组件
    comp = a.get_editor_property('skeletal_mesh_component')
    if comp:
        try:
            mesh = comp.get_editor_property('skeletal_mesh_asset')
            log('  mesh=' + (mesh.get_name() if mesh else 'NONE'))
        except Exception:
            pass
        for prop in ('visible', 'hidden_in_game', 'b_visible', 'force_disabled'):
            try:
                log('  comp.' + prop + '=' + str(comp.get_editor_property(prop)))
            except Exception:
                pass
    # 强制取消隐藏（本次诊断就修）
    changed = False
    for prop in ('hidden', 'b_hidden', 'hidden_in_game', 'b_hidden_in_game'):
        try:
            if a.get_editor_property(prop) == True:
                a.set_editor_property(prop, False)
                log('  FIXED: set ' + prop + '=False')
                changed = True
        except Exception:
            pass
    if comp:
        for prop in ('hidden_in_game', 'visible'):
            try:
                v = comp.get_editor_property(prop)
                if (prop == 'hidden_in_game' and v == True) or (prop == 'visible' and v == False):
                    comp.set_editor_property(prop, (False if prop == 'hidden_in_game' else True))
                    log('  FIXED: comp.' + prop)
                    changed = True
            except Exception:
                pass
    if changed:
        log('  >>> actor was hidden-in-game, now fixed')

# 保存关卡（如果有修复）
try:
    unreal.EditorAssetLibrary.save_asset('/Game/MV/Maps/MV_Stage', only_if_is_dirty=False)
    log('saved level')
except Exception as e:
    log('save err ' + str(e)[:80])
log('DONE')
