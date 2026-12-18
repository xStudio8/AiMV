# -*- coding: utf-8 -*-
"""隐藏 VirtualSetMediaInput3（白屏），避免 MV 渲染出现白屏。可回滚。"""
import unreal

MARK = '===ACOM_HI==='
def log(s): print(MARK + ' ' + str(s))

sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

targets = []
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if a.get_actor_label() == 'VirtualSetMediaInput3':
        targets.append(a)

log('found Input3 count=' + str(len(targets)))
for a in targets:
    # 双保险：编辑器隐藏 + 游戏中隐藏（MRQ -game 模式只看 hidden in game）
    before = a.get_editor_property('hidden')
    try:
        a.set_editor_property('hidden', True)
        log('  hidden: %s -> True' % before)
    except Exception as e:
        log('  set hidden err ' + str(e)[:70])
    try:
        a.set_actor_hidden_in_game(True)
        log('  hidden_in_game = True (OK)')
    except Exception as e:
        log('  set_actor_hidden_in_game err ' + str(e)[:70])
    # 备用：直接改 bHidden 属性（MRQ -game 模式实际读这个）
    try:
        a.set_editor_property('b_hidden', True)
        log('  b_hidden = True (OK)')
    except Exception as e:
        log('  b_hidden err ' + str(e)[:70])
    # 同时隐藏它的相机（如果有子相机）
    loc = a.get_actor_location()
    log('  loc=(%.0f,%.0f,%.0f)' % (loc.x, loc.y, loc.z))

try:
    sub.save_current_level()
    log('level saved')
except Exception as e:
    log('save err ' + str(e)[:80])
log('DONE')
