# -*- coding: utf-8 -*-
"""只测 MetaHuman 演示序列的绑定类型。只读。"""
import unreal
MARK = '===ACOM_MHB==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary
seq = eal.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
if not seq:
    log('SEQ MISSING')
else:
    log('SEQ cls=%s' % seq.get_class().get_name())
    try:
        binds = seq.get_bindings()
        log('bindings=%d' % len(binds))
        pos = spawn = 0
        for b in binds:
            try:
                name = str(b.get_name())
            except Exception:
                name = '?'
            try:
                is_spawn = b.get_object_template() is not None
            except Exception:
                is_spawn = False
            if is_spawn: spawn += 1
            else: pos += 1
            log('  %-45s %s' % (name[:45], 'SPAWN' if is_spawn else 'POSSESS'))
        log('SUMMARY possessable=%d spawnable=%d' % (pos, spawn))
    except Exception as e:
        log('ERR %s' % str(e)[:120])
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_mh_bindings_result.txt", _L)
except Exception:
    pass
