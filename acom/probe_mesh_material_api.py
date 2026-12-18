# -*- coding: utf-8 -*-
"""探测：如何给 SkeletalMesh/StaticMesh 资产指派材质（非组件）。"""
import unreal
MARK = '===ACOM_MM==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

p = '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516'
obj = unreal.EditorAssetLibrary.load_asset(p)
log('class=' + obj.get_class().get_name())

# 方法枚举
log('--- methods containing material ---')
for m in dir(obj):
    if 'material' in m.lower():
        log('  ' + m)

# EditorSkeletalMeshLibrary / EditorStaticMeshLibrary
for lib in ('EditorSkeletalMeshLibrary', 'EditorStaticMeshLibrary', 'SkeletalMeshEditorSubsystem', 'StaticMeshEditorSubsystem'):
    if hasattr(unreal, lib):
        L = getattr(unreal, lib)
        ms = [m for m in dir(L) if 'material' in m.lower()]
        log(lib + ': ' + str(ms[:20]))

log('--- try APIs ---')
mic = unreal.EditorAssetLibrary.load_asset('/Game/MV/MaterialTemplates/M_TPL_PBR')
if not mic:
    log('no master')
for meth, args in (
    ('set_material', (0, mic)),
    ('set_material_slot', (0, mic)),
):
    try:
        r = getattr(obj, meth)(*args)
        log(meth + ' OK ' + str(r))
    except Exception as e:
        log(meth + ' err ' + str(e)[:80])

log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_mesh_material_api_result.txt", _L)
except Exception:
    pass
