# -*- coding: utf-8 -*-
"""在副本序列上测试正确的 spawnable 转换顺序，每步验证。不碰真实资产。"""
import unreal
MARK = '===ACOM_SO==='
def log(s): print(MARK + ' ' + str(s))
eal = unreal.EditorAssetLibrary
SEQX = unreal.MovieSceneSequenceExtensions
SRC = '/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence'
TEST = '/Game/MetaHuman/Sequencer/_SpawnConvertTest'

# 1) 建测试副本
if eal.does_asset_exist(TEST):
    eal.delete_asset(TEST)
ok = eal.duplicate_asset(SRC, TEST)
log('duplicate=%s' % ok)
seq = eal.load_asset(TEST)
if not seq:
    log('FAIL load test'); raise SystemExit

def stats(tag):
    b = list(seq.get_bindings())
    p = s = 0
    for x in b:
        try:
            if x.get_object_template() is not None: s += 1
            else: p += 1
        except Exception:
            p += 1
    log('%s total=%d possessable=%d spawnable=%d' % (tag, len(b), p, s))

stats('BEFORE')

# 加载关卡找 Actor
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MetaHuman/Levels/MH_Turntable')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
actors = {}
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    actors[a.get_actor_label()] = a

# 找第一个能匹配的 possessable（key 灯光）
binds = list(seq.get_bindings())
target = None
for bp in binds:
    nm = str(bp.get_name())
    if nm == 'key' and nm in actors:
        target = (bp, actors[nm]); break
if not target:
    log('no target found'); raise SystemExit
bp, actor = target
log('target=%s actor=%s' % (bp.get_name(), actor.get_name()))

# 方法A：先 add spawnable，再 move(old->new)，再删旧 possessable
new_bp = SEQX.add_spawnable_from_instance(seq, actor)
new_id = SEQX.get_binding_id(seq, new_bp)
old_id = SEQX.get_binding_id(seq, bp)
log('new_id=%s old_id=%s' % (str(new_id)[:30], str(old_id)[:30]))
stats('AFTER_ADD')

# 试 move：把旧 binding 内容搬到新 binding
try:
    bp.move_binding_contents(new_id)
    log('move(old->new) OK')
except Exception as e:
    log('move(old->new) FAIL %s' % str(e)[:120])
stats('AFTER_MOVE')

# 试 set：标记旧 binding 指向新 spawnable
try:
    bp.set_spawnable_binding_id(new_id)
    log('set_spawnable OK')
except Exception as e:
    log('set_spawnable FAIL %s' % str(e)[:120])
stats('AFTER_SET')

# 不保存测试资产（避免污染），仅观察
log('DONE (test asset not modified permanently)')
