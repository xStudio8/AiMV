# -*- coding: utf-8 -*-
"""精确列出待修复 mesh 的材质槽 + 每槽贴图，供修复器生成 MIC 映射。只读。"""
import unreal
MARK = '===ACOM_FT==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary

TARGETS = [
    '/Game/CC5/Tifa_ARP/Tifa_ARP',
    '/Game/CC5/CC3_Base_Plus/CC3_Base_Plus',
    '/Game/CC5/SourMiku_ARP/SourMiku_ARP',
    '/Game/CC5/Miku_ARP/Miku_ARP',
]

def tex_of(mi):
    """读材质实例的贴图参数，返回 '参数名=贴图名' 列表。"""
    out = []
    if not isinstance(mi, unreal.MaterialInstanceConstant):
        return out
    try:
        vals = mi.get_editor_property('texture_parameter_values')
    except Exception:
        return out
    for v in vals:
        try:
            name = str(v.parameter_info.name)
        except Exception:
            name = '?'
        tex = v.parameter_value
        if tex:
            out.append('%s=%s' % (name, tex.get_name()))
    return out

def parent_of(mi):
    try:
        p = mi.get_editor_property('parent')
        return p.get_name() if p else 'None'
    except Exception as e:
        return 'ERR'

for mesh_path in TARGETS:
    obj = eal.load_asset(mesh_path)
    if not obj:
        log('MESH MISSING %s' % mesh_path)
        continue
    mats = obj.get_editor_property('materials')
    log('MESH %s class=%s slots=%d' % (
        mesh_path, obj.get_class().get_name(), len(mats)))
    for i, sm in enumerate(mats):
        try:
            slot = str(sm.get_editor_property('material_slot_name'))
        except Exception:
            slot = '?'
        mi = sm.get_editor_property('material_interface')
        if not mi:
            log('  [%02d] slot=%s mat=None' % (i, slot))
            continue
        log('  [%02d] slot=%s mat=%s cls=%s parent=%s tex=[%s]' % (
            i, slot, mi.get_name(), mi.get_class().get_name(),
            parent_of(mi), ','.join(tex_of(mi))))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_fix_targets_result.txt", _L)
except Exception:
    pass
