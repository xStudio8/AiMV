# -*- coding: utf-8 -*-
"""只读探测：现有 MaterialTemplates 母材质状态 + UE 材质节点 API 能力。"""
import unreal

MARK = '===ACOM_MTP==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

TPL = '/Game/MV/MaterialTemplates'
log('dir exists=' + str(unreal.EditorAssetLibrary.does_directory_exist(TPL)))
for p in unreal.EditorAssetLibrary.list_assets(TPL, recursive=True):
    log('  asset ' + p)

log('--- MaterialEditingLibrary API ---')
mel = unreal.MaterialEditingLibrary
methods = [m for m in dir(mel) if not m.startswith('_')]
for key in ('create_material_expression', 'connect_material_property', 'connect_material_expressions',
            'create_material_function', 'recompile_material', 'set_material_instance_'):
    hits = [m for m in methods if key in m]
    log('  %s -> %s' % (key, hits[:8]))

log('--- 相关表达式类 ---')
for cls in ('MaterialExpressionTextureSampleParameter2D',
            'MaterialExpressionScalarParameter', 'MaterialExpressionVectorParameter',
            'MaterialExpressionLinearInterpolate', 'MaterialExpressionStep',
            'MaterialExpressionFloor', 'MaterialExpressionMultiply',
            'MaterialExpressionFresnel', 'MaterialExpressionVertexNormalWS',
            'MaterialExpressionWorldPosition', 'MaterialExpressionCameraVectorWS',
            'MaterialExpressionDotProduct', 'MaterialExpressionOneMinus',
            'MaterialExpressionIf', 'MaterialExpressionClamp', 'MaterialExpressionConstant',
            'MaterialExpressionStaticSwitchParameter'):
    ok = hasattr(unreal, cls)
    log('  %s = %s' % (cls, ok))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_material_templates_result.txt", _L)
except Exception:
    pass
