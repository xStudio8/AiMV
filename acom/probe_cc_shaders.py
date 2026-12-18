# -*- coding: utf-8 -*-
"""探测 CC_Shaders 母材质参数接口 + CC5 角色材质槽映射，判断复用可行性。
只读，不修改任何资产。避开 Material.expressions 反射（会卡死）。"""
import unreal
MARK = '===ACOM_CCP==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary

MASTERS = [
    '/Game/CC_Shaders/SkinShader/RL_HQSkin',
    '/Game/CC_Shaders/SkinShader/RL_LWSkin',
    '/Game/CC_Shaders/HairShader/RL_Hair',
    '/Game/CC_Shaders/HairShader/RL_Hair_Specular',
    '/Game/CC_Shaders/EyeShader/RL_EyeRefractive',
    '/Game/CC_Shaders/EyelashShader/RL_Eyelash',
    '/Game/CC_Shaders/TearLineShader/RL_TearLine',
    '/Game/CC_Shaders/GumsTongueTeethShader/RL_GumsTongueTeeth',
    '/Game/CC_Shaders/StandardShader/RL_Standard',
    '/Game/CC_Shaders/StandardShader/RL_Standard_Opacity',
    '/Game/CC_Shaders/RL_SSS/RL_SSS',
    '/Game/CC_Shaders/EyeOcclusionShader/RL_EyeOcclusion',
]

log('--- MASTER MATERIALS ---')
for p in MASTERS:
    m = eal.load_asset(p)
    if not m:
        log('MISSING %s' % p)
        continue
    cls = m.get_class().get_name()
    # 用 MaterialEditingLibrary 安全查询参数名（无头可用）
    out = [p.rsplit('/', 1)[-1], cls]
    for label, fn in [
        ('scalar', mel.get_scalar_parameter_names),
        ('vector', mel.get_vector_parameter_names),
        ('texture', mel.get_texture_parameter_names),
        ('switch', mel.get_static_switch_parameter_names),
    ]:
        try:
            names = [str(n) for n in fn(m)]
            out.append('%s=%d[%s]' % (label, len(names), ','.join(names[:8])))
        except Exception as e:
            out.append('%s=ERR(%s)' % (label, str(e)[:30]))
    log(' | '.join(out))

log('--- CC5 ROLE MATERIAL SLOTS ---')
for mesh_path in [
    '/Game/CC5/CC3_Base_Plus/CC3_Base_Plus',
    '/Game/CC5/SourMiku_ARP/SourMiku_ARP',
    '/Game/CC5/Tifa_ARP/Tifa_ARP',
]:
    obj = eal.load_asset(mesh_path)
    if not obj:
        log('MESH MISSING %s' % mesh_path)
        continue
    mats = obj.get_editor_property('materials')
    log('MESH %s slots=%d' % (mesh_path.rsplit('/', 1)[-1], len(mats)))
    for i, sm in enumerate(mats):
        mi = sm.get_editor_property('material_interface')
        if not mi:
            continue
        info = '  [%02d] slot=%s mat=%s cls=%s' % (
            i, str(sm.get_editor_property('material_slot_name')),
            mi.get_name(), mi.get_class().get_name())
        if isinstance(mi, unreal.MaterialInstanceConstant):
            try:
                par = mel.get_material_instance_parent(mi)
                info += ' parent=%s' % (par.get_name() if par else 'None')
            except Exception as e:
                info += ' parent_err=%s' % str(e)[:30]
        log(info)
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_cc_shaders_result.txt", _L)
except Exception:
    pass
