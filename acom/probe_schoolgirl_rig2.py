# -*- coding: utf-8 -*-
"""探测 v2：用 SkeletalMesh.get_bone_name 精确对比骨架骨骼；AssetRegistry 找 GASP 动画。只读。"""
import unreal
MARK = '===ACOM_SGR2==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

MESHES = {
    'SchoolGirl': '/Game/SchoolGirl/Mesh/SK_SchoolGirl_CasualOutfit',
    'Manny_QS_Demo': '/Game/Animations/QS_MM_Sample/Demo/Characters/Manny/SKM_Manny',
    'Manny_Main': '/Game/Characters/Mannequins/Meshes/SKM_Manny',
}

def mesh_bones(mesh_path):
    obj = eal.load_asset(mesh_path)
    if not obj:
        return None, 'MISSING'
    n = obj.get_num_bones()
    names = [str(obj.get_bone_name(i)) for i in range(n)]
    return names, 'OK'

base_names = None
for label, path in MESHES.items():
    names, status = mesh_bones(path)
    if names is None:
        log('%s %s' % (label, status))
        continue
    log('%s bones=%d' % (label, len(names)))
    log('  first40=%s' % ','.join(names[:40]))
    if label == 'SchoolGirl':
        base_names = names

# GASP 动画：用 AssetRegistry
log('--- GASP via AssetRegistry ---')
ar = unreal.AssetRegistryHelpers.get_asset_registry()
sp = unreal.ARFilter()
sp.package_path = '/Game/Animations/GASP/Animations'
gasp = ar.get_assets(sp)
log('GASP assets=%d' % len(gasp))
gasp_skel = {}
for ad in gasp[:8]:
    p = str(ad.package_name)
    obj = eal.load_asset(p)
    if not obj:
        continue
    try:
        sk = obj.get_editor_property('skeleton')
        nm = sk.get_name() if sk else 'None'
    except Exception:
        nm = 'ERR'
    gasp_skel[nm] = gasp_skel.get(nm, 0) + 1
    log('  %s cls=%s skeleton=%s' % (p.rsplit('/', 1)[-1], obj.get_class().get_name(), nm))
log('GASP skeleton summary=%s' % gasp_skel)

# 骨骼名集合对比：SchoolGirl vs Manny
manny_names, _ = mesh_bones(MESHES['Manny_QS_Demo'])
if base_names and manny_names:
    sb, mb = set(base_names), set(manny_names)
    log('=== OVERLAP SchoolGirl(%d) vs Manny(%d) ===' % (len(sb), len(mb)))
    log('common=%d onlySG=%d onlyManny=%d' % (len(sb & mb), len(sb - mb), len(mb - sb)))
    log('onlySG(前30)=%s' % ','.join(sorted(sb - mb)[:30]))
    log('onlyManny(前30)=%s' % ','.join(sorted(mb - sb)[:30]))
    # 核心人形骨骼是否都在
    core = ['root','pelvis','spine_01','spine_02','spine_03','clavicle_l','upperarm_l',
            'lowerarm_l','hand_l','thigh_l','calf_l','foot_l','head','neck']
    log('core bones in SchoolGirl: %s' % ','.join('%s=%s' % (b, b in sb) for b in core))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_schoolgirl_rig2_result.txt", _L)
except Exception:
    pass
