# -*- coding: utf-8 -*-
"""探测 spawnable 转换 API + 加载关卡后 possessable 能否解析到 Actor。只读。"""
import unreal
MARK = '===ACOM_SA==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

SEQX = unreal.MovieSceneSequenceExtensions
# 1) 列出 SequenceExtensions 相关 API
apis = [m for m in dir(SEQX) if 'bind' in m.lower() or 'spawn' in m.lower() or 'object' in m.lower()]
log('SEQX bind/spawn APIs=%s' % apis)

# 2) 加载关卡
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ok = sub.load_level('/Game/MetaHuman/Levels/MH_Turntable')
log('load_level=%s' % ok)
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

# 3) 列出关卡里的 Actor（名字+类）
actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
log('level actors=%d' % len(actors))
for a in actors[:40]:
    log('  ACTOR %-35s cls=%s' % (a.get_actor_label()[:35], a.get_class().get_name()))

# 4) 序列 possessable 能否解析
seq = unreal.EditorAssetLibrary.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
binds = seq.get_bindings()
log('seq bindings=%d' % len(binds))
# 试 get_binding_object
for b in binds[:8]:
    gid = b.get_binding_id()
    nm = str(b.get_name())
    found = None
    for api in ('get_binding_object', 'find_binding_object'):
        if hasattr(SEQX, api):
            try:
                obj = getattr(SEQX, api)(seq, gid)
                if obj:
                    found = '%s=%s' % (api, obj.get_name() if hasattr(obj,'get_name') else str(obj)[:30])
                    break
            except Exception as e:
                found = '%s ERR %s' % (api, str(e)[:30])
    log('  BIND %-35s -> %s' % (nm[:35], found or 'NOT FOUND'))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_spawnable_api_result.txt", _L)
except Exception:
    pass
