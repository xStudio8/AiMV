# -*- coding: utf-8 -*-
"""只读：查 MetaHuman 演示关卡/序列的绑定关系，为短测渲染选正确关卡。"""
import unreal
MARK = '===ACOM_MHL==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

# 1) 列出 MetaHuman 关卡
for lvl in ['/Game/MetaHuman/Levels/MH_Turntable']:
    a = eal.load_asset(lvl)
    log('LEVEL %s exists=%s cls=%s' % (
        lvl, bool(a), a.get_class().get_name() if a else '-'))

# 2) 序列绑定（从 level sequence 的 movie scene 拿 possessable/spawnable binding）
seq = eal.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
if not seq:
    log('SEQ MISSING')
else:
    log('SEQ loaded cls=%s' % seq.get_class().get_name())
    try:
        ms = seq.get_editor_property('movie_scene')
        bindings = ms.get_editor_property('bindings')
        log('SEQ bindings=%d' % len(bindings))
        for b in bindings[:15]:
            try:
                nm = str(b.get_name())
                cls = b.get_editor_property('binding_type')
            except Exception as e:
                nm, cls = '?', str(e)[:30]
            log('  binding name=%s type=%s' % (nm, cls))
    except Exception as e:
        log('SEQ binding read ERR %s' % str(e)[:120])
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_mh_level_result.txt", _L)
except Exception:
    pass
