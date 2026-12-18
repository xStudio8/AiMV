# -*- coding: utf-8 -*-
"""定位：材质写回后是否持久化——同进程读回 + save_asset 返回值。"""
import unreal
MARK = '===ACOM_VMP==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
mesh_path = '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516'
mic_path = '/Game/MV/MaterialTemplates/Instances/MI_SourMiku_Dance_0060_5516_PBR'

def read_mats(tag):
    obj = eal.load_asset(mesh_path)
    mats = obj.get_editor_property('materials')
    names = set()
    for m in mats:
        mi = m.get_editor_property('material_interface')
        names.add(mi.get_name() if mi else 'None')
    log('%s slots=%d set=%s' % (tag, len(mats), sorted(names)))

read_mats('before')

mic = eal.load_asset(mic_path)
obj = eal.load_asset(mesh_path)
mats = obj.get_editor_property('materials')
for m in mats:
    m.set_editor_property('material_interface', mic)
obj.set_editor_property('materials', mats)
log('written_in_memory')

ret = eal.save_asset(mesh_path, only_if_is_dirty=False)
log('save_asset ret=%s' % ret)

read_mats('after_same_proc')
log('DONE')
