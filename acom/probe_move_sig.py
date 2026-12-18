# -*- coding: utf-8 -*-
"""探测 move_binding_contents / set_spawnable_binding_id 的准确签名。"""
import unreal
MARK = '===ACOM_MV2==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

seq = unreal.EditorAssetLibrary.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
bp = list(seq.get_bindings())[1]
for name in ('move_binding_contents', 'set_spawnable_binding_id', 'assign', 'copy'):
    fn = getattr(bp, name, None)
    log('%s doc=%s' % (name, (getattr(fn, '__doc__', '') or '')[:400]))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_move_sig_result.txt", _L)
except Exception:
    pass
