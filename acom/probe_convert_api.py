# -*- coding: utf-8 -*-
"""探测 UE 是否有原子性的 possessable→spawnable 转换 API。只读。"""
import unreal
MARK = '===ACOM_CV2==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

# 遍历所有含 Binding/MovieScene 的类，找 convert 相关方法
keywords = ('convert', 'migrate', 'move_binding', 'spawnable', 'possessable')
found = []
for name in dir(unreal):
    if not any(k in name.lower() for k in ('binding', 'moviescene', 'sequencer')):
        continue
    cls = getattr(unreal, name)
    if not isinstance(cls, type):
        continue
    for m in dir(cls):
        if any(k in m.lower() for k in keywords):
            found.append('%s.%s' % (name, m))
log('CONVERT APIs (%d):' % len(found))
for f in sorted(set(found)):
    log('  ' + f)

# move_binding_contents 完整 doc
seq = unreal.EditorAssetLibrary.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
bp = list(seq.get_bindings())[1]
log('move doc: %s' % (bp.move_binding_contents.__doc__ or '')[:500])
log('set_spawn doc: %s' % (bp.set_spawnable_binding_id.__doc__ or '')[:500])
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_convert_api_result.txt", _L)
except Exception:
    pass
