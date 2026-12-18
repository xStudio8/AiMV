# -*- coding: utf-8 -*-
"""把 MetaHumanSample_Sequence 的 possessable 绑定转为 spawnable（-game MRQ 可靠）。

原理：用 UE 官方 API MovieSceneBindingProxy.set_spawnable_binding_id +
move_binding_contents（即编辑器"Convert to Spawnable"的底层机制）。

安全：
  - 转换前已备份 uasset 到 Scripts/MV/acom/_backup_MetaHumanSample_Sequence.uasset
  - 只转能在关卡里找到 Actor 的 possessable；找不到的跳过（避免空 spawnable 破坏轨道）
  - DRY=1 只预览匹配，不修改

运行：acom_mh_spawn.bat
"""
import os
import unreal
MARK = '===ACOM_MHS==='
def log(s): print(MARK + ' ' + str(s))

DRY = os.environ.get('MHS_DRY', '') == '1'
SEQ_PATH = '/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence'
LEVEL = '/Game/MetaHuman/Levels/MH_Turntable'

SEQX = unreal.MovieSceneSequenceExtensions

# 加载关卡（possessable 绑定靠关卡 Actor 解析）
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level(LEVEL)
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

# 建立关卡 Actor 索引：label -> actor（用于按绑定名匹配）
actors = {}
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    try:
        actors[a.get_actor_label()] = a
    except Exception:
        pass
log('level actors indexed=%d' % len(actors))

seq = unreal.EditorAssetLibrary.load_asset(SEQ_PATH)
if not seq:
    log('FAIL seq load')
else:
    binds = list(seq.get_bindings())
    log('seq bindings=%d' % len(binds))
    converted = skipped = already = 0
    for bp in binds:
        try:
            name = str(bp.get_name())
            obj_tmpl = bp.get_object_template()
        except Exception as e:
            log('  SKIP bad binding %s' % str(e)[:40])
            continue
        if obj_tmpl is not None:
            already += 1
            continue  # 已是 spawnable

        # 找关卡里的 Actor：先按 label 精确匹配，再按 label 包含匹配
        actor = actors.get(name)
        if not actor:
            for lbl, a in actors.items():
                if name and (name in lbl or lbl in name):
                    actor = a
                    break
        if not actor:
            # 用 locate_bound_objects 兜底（resolve binding）
            try:
                bid = SEQX.get_binding_id(bp)
                found = SEQX.locate_bound_objects(seq, bid, None)
                if found and len(found) > 0:
                    actor = found[0]
            except Exception:
                pass
        if not actor:
            log('  SKIP %-40s (关卡无匹配Actor)' % name[:40])
            skipped += 1
            continue
        log('  CONVERT %-38s -> %s' % (name[:38], actor.get_class().get_name()))

        if DRY:
            converted += 1
            continue

        # 正确流程：先建 spawnable 拿 binding id，再让旧 possessable 迁移轨道到它
        try:
            new_bp = SEQX.add_spawnable_from_instance(seq, actor)
            new_bid = SEQX.get_binding_id(seq, new_bp)
            log('    new spawnable id=%s' % str(new_bid)[:36])
        except Exception as e:
            log('    FAIL add_spawnable: %s' % str(e)[:80])
            skipped += 1
            continue
        try:
            bp.set_spawnable_binding_id(new_bid)
            log('    set_spawnable_binding_id OK')
        except Exception as e:
            log('    WARN set_spawnable_binding_id: %s' % str(e)[:60])
        try:
            bp.move_binding_contents(new_bid)
            log('    move_binding_contents OK')
        except Exception as e:
            log('    WARN move_binding_contents: %s' % str(e)[:60])
        converted += 1

    log('SUMMARY converted=%d already_spawn=%d skipped=%d dry=%s' % (
        converted, already, skipped, DRY))
    if not DRY:
        unreal.EditorAssetLibrary.save_asset(SEQ_PATH, only_if_is_dirty=False)
        log('saved')
log('DONE')
