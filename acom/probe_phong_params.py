# -*- coding: utf-8 -*-
"""探测 FBXLegacyPhongSurfaceMaterial 实例的参数名与贴图绑定，评估能否迁移到新 MIC。只读。"""
import unreal
MARK = '===ACOM_PPP==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

def dump(path):
    mi = eal.load_asset(path)
    if not mi:
        log('MISSING ' + path); return
    log('--- %s ---' % path.rsplit('/', 1)[-1])
    for attr in ('scalar_parameter_values', 'vector_parameter_values', 'texture_parameter_values'):
        try:
            vals = mi.get_editor_property(attr)
        except Exception as e:
            log('%s ERR %s' % (attr, str(e)[:40])); continue
        for v in vals:
            try:
                info = v.parameter_info
                name = str(info.name)
            except Exception:
                name = '?'
            if 'texture' in attr:
                tex = v.parameter_value
                log('  TEX %s = %s' % (name, tex.get_name() if tex else 'None'))
            elif 'vector' in attr:
                c = v.parameter_value
                log('  VEC %s = (%.2f,%.2f,%.2f,%.2f)' % (name, c.r, c.g, c.b, c.a))
            else:
                log('  SCL %s = %.3f' % (name, v.parameter_value))

for p in [
    '/Game/CC5/CC3_Base_Plus/Std_Skin_Body',
    '/Game/CC5/SourMiku_ARP/SourMiku-body1',
    '/Game/CC5/SourMiku_ARP/SourMiku-髮',
    '/Game/CC5/SourMiku_ARP/SourMiku-白1',
]:
    dump(p)
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_phong_params_result.txt", _L)
except Exception:
    pass
