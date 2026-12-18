# -*- coding: utf-8 -*-
"""极简测试：无头模式能否创建最简材质（1节点）——定位卡死边界。"""
import unreal
MARK = '===ACOM_SM==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

log('start')
eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
p = '/Game/MV/MaterialTemplates/M_PROBE'
if eal.does_asset_exist(p):
    eal.delete_asset(p)
    log('deleted old')
eal.make_directory('/Game/MV/MaterialTemplates')
log('dir ready')
mat = at.create_asset('M_PROBE', '/Game/MV/MaterialTemplates',
                      unreal.Material, unreal.MaterialFactoryNew())
log('created=' + str(mat is not None))
exprs = mat.get_editor_property('expressions')
log('exprs read count=' + str(len(exprs)))
n = unreal.MaterialEditingLibrary.create_material_expression(
    mat, unreal.MaterialExpressionVectorParameter, -400, 0)
log('node created=' + str(n is not None))
n.set_editor_property('parameter_name', 'TestColor')
log('param set')
unreal.MaterialEditingLibrary.connect_material_property(
    n, 'RGB', unreal.MaterialProperty.MP_BASE_COLOR)
log('connected')
unreal.MaterialEditingLibrary.recompile_material(mat)
log('recompiled')
eal.save_asset(p, only_if_is_dirty=False)
log('saved')
eal.delete_asset(p)
log('cleaned')
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_simple_material_result.txt", _L)
except Exception:
    pass
