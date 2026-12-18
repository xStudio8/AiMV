# -*- coding: utf-8 -*-
"""只读复核：确认 MIC 生成、父类正确、mesh 材质槽指向 MIC。"""
import unreal
MARK = '===ACOM_VMA==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
mic_path = '/Game/MV/MaterialTemplates/Instances/MI_SourMiku_Dance_0060_5516_PBR'
mesh_path = '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516'

mic = eal.load_asset(mic_path)
log('MIC exist=%s' % bool(mic))
if mic:
    try:
        parent = mic.get_editor_property('parent')
        log('MIC parent=%s' % (parent.get_name() if parent else 'None'))
    except Exception as e:
        log('MIC parent err %s' % str(e)[:60])

obj = eal.load_asset(mesh_path)
mats = obj.get_editor_property('materials')
names = set()
for m in mats:
    mi = m.get_editor_property('material_interface')
    names.add(mi.get_name() if mi else 'None')
log('slots=%d' % len(mats))
log('materials set=%s' % sorted(names))
log('DONE')
