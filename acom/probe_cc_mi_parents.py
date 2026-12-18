# -*- coding: utf-8 -*-
"""探测 CC5 角色现有 MI 的 parent 指向 + 参数覆盖，判断能否作为克隆模板。只读。"""
import unreal
MARK = '===ACOM_CMP==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

def inspect_mi(path):
    mi = eal.load_asset(path)
    if not mi:
        log('MISSING %s' % path)
        return
    cls = mi.get_class().get_name()
    try:
        par = mi.get_editor_property('parent')
        par_name = par.get_name() if par else 'None'
    except Exception as e:
        par_name = 'ERR %s' % str(e)[:40]
    n_scalar = n_vec = n_tex = -1
    try: n_scalar = len(mi.get_editor_property('scalar_parameter_values'))
    except Exception: pass
    try: n_vec = len(mi.get_editor_property('vector_parameter_values'))
    except Exception: pass
    try: n_tex = len(mi.get_editor_property('texture_parameter_values'))
    except Exception: pass
    log('%s cls=%s parent=%s scalar=%d vec=%d tex=%d' % (
        path.rsplit('/', 1)[-1], cls, par_name, n_scalar, n_vec, n_tex))

for p in [
    '/Game/CC5/CC3_Base_Plus/Std_Skin_Head',
    '/Game/CC5/CC3_Base_Plus/Std_Skin_Body',
    '/Game/CC5/CC3_Base_Plus/Std_Hair',
    '/Game/CC5/CC3_Base_Plus/Std_Eye_L',
    '/Game/CC5/SourMiku_ARP/SourMiku-body1',
    '/Game/CC5/SourMiku_ARP/SourMiku-髮',
    '/Game/CC5/SourMiku_ARP/SourMiku-白1',
]:
    inspect_mi(p)
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_cc_mi_parents_result.txt", _L)
except Exception:
    pass
