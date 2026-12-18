# -*- coding: utf-8 -*-
"""探测：SkeletalMesh/StaticMesh 材质数组正确写入方式（结构体 material_interface）。"""
import unreal
MARK = '===ACOM_SMM2==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

eal = unreal.EditorAssetLibrary
p = '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516'
mat = eal.load_asset('/Game/MV/MaterialTemplates/M_TPL_PBR')
obj = eal.load_asset(p)
log('mesh=%s mat=%s' % (obj.get_class().get_name(), mat.get_name() if mat else 'NONE'))

mats = obj.get_editor_property('materials')
log('count=%d elem_type=%s' % (len(mats), type(mats[0]).__name__ if mats else 'EMPTY'))

if mats:
    e0 = mats[0]
    for fn in ('material_interface', 'material_slot_name', 'uv_channel_data', 'material_slot_index'):
        try:
            v = e0.get_editor_property(fn)
            log('field %s = %s' % (fn, (v.get_name() if hasattr(v, 'get_name') else str(v))[:60]))
        except Exception as e:
            log('field %s err %s' % (fn, str(e)[:60]))

newmats = []
for m in mats:
    m.set_editor_property('material_interface', mat)
    newmats.append(m)
try:
    obj.set_editor_property('materials', newmats)
    log('SET OK count=%d' % len(newmats))
    eal.save_asset(p, only_if_is_dirty=False)
    log('SAVED')
except Exception as e:
    log('SET err ' + str(e)[:120])

after = obj.get_editor_property('materials')
for i in sorted(set([0, len(after) - 1])):
    mi = after[i].get_editor_property('material_interface')
    log('verify[%d]=%s' % (i, mi.get_name() if mi else 'None'))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_set_mesh_materials_v2_result.txt", _L)
except Exception:
    pass
