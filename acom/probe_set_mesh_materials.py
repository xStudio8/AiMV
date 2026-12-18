# -*- coding: utf-8 -*-
"""探测并实测：给 SkeletalMesh/StaticMesh 资产设置材质数组的正确 API。"""
import unreal
MARK = '===ACOM_SMM==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

eal = unreal.EditorAssetLibrary
p = '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516'
mic = eal.load_asset('/Game/MV/MaterialTemplates/M_TPL_PBR')
obj = eal.load_asset(p)
log('mesh=%s mic=%s' % (obj.get_class().get_name(), mic.get_name() if mic else 'NONE'))

# 1) 读 materials 属性（对 Mesh 应该是安全的，之前卡的是 Material.expressions）
mats = None
try:
    mats = obj.get_editor_property('materials')
    log('materials read OK count=%d' % len(mats))
except Exception as e:
    log('materials read err ' + str(e)[:100])

# 2) 写 materials 数组
if mats is not None and mic:
    newmats = [mic] * max(1, len(mats))
    try:
        obj.set_editor_property('materials', newmats)
        log('materials SET OK count=%d' % len(newmats))
        eal.save_asset(p, only_if_is_dirty=False)
        log('SAVED')
    except Exception as e:
        log('materials SET err ' + str(e)[:100])

# 3) 验证
try:
    after = obj.get_editor_property('materials')
    log('verify count=%d first=%s' % (len(after), after[0].get_name() if after and after[0] else 'None'))
except Exception as e:
    log('verify err ' + str(e)[:80])
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_set_mesh_materials_result.txt", _L)
except Exception:
    pass
