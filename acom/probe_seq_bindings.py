# -*- coding: utf-8 -*-
"""对比 ACOM 序列 vs MetaHuman 序列的绑定类型（possessable/spawnable）。只读。"""
import unreal
MARK = '===ACOM_SB==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

SEQS = {
    'ACOM_FIRST': '/Game/MV/FirstSound/Sequences/FIRST_Master',
    'ACOM_彩虹': '/Game/MV/Sequences/彩虹节拍/MV_Master_lanruo',
    'MH_Demo': '/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence',
}

def analyze(path):
    seq = eal.load_asset(path)
    if not seq:
        log('%s MISSING' % path)
        return
    log('--- %s cls=%s ---' % (path.rsplit('/', 1)[-1], seq.get_class().get_name()))
    try:
        binds = seq.get_bindings()
    except Exception as e:
        log('  get_bindings ERR %s' % str(e)[:100])
        return
    log('  bindings=%d' % len(binds))
    pos = spawn = 0
    for b in binds:
        try:
            name = str(b.get_name())
        except Exception:
            name = '?'
        try:
            tmpl = b.get_object_template()
            is_spawn = tmpl is not None
        except Exception:
            is_spawn = False
        if is_spawn:
            spawn += 1
        else:
            pos += 1
        log('    %-40s %s' % (name[:40], 'SPAWN' if is_spawn else 'POSSESS'))
    log('  SUMMARY possessable=%d spawnable=%d' % (pos, spawn))

for label, path in SEQS.items():
    analyze(path)
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_seq_bindings_result.txt", _L)
except Exception:
    pass
