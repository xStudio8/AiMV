# -*- coding: utf-8 -*-
"""探测 v3：精简版，只做骨骼名对比（纯资产读取，避开 AssetRegistry 全量扫描）。只读。"""
import unreal
MARK = '===ACOM_SG3==='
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

def mesh_bones(path):
    obj = eal.load_asset(path)
    if not obj:
        return None
    try:
        n = obj.get_num_bones()
        return [str(obj.get_bone_name(i)) for i in range(n)]
    except Exception as e:
        log('  bone read err %s' % str(e)[:40])
        return None

names = {}
for label, path in MESHES.items():
    b = mesh_bones(path)
    names[label] = b
    if b:
        log('%s bones=%d' % (label, len(b)))
    else:
        log('%s FAIL' % label)

sg = names.get('SchoolGirl')
mn = names.get('Manny_QS_Demo')
if sg:
    log('SG first30=%s' % ','.join(sg[:30]))
if mn:
    log('Manny first30=%s' % ','.join(mn[:30]))
if sg and mn:
    a, b = set(sg), set(mn)
    log('OVERLAP sg=%d manny=%d common=%d onlySG=%d onlyManny=%d' % (
        len(a), len(b), len(a & b), len(a - b), len(b - a)))
    log('onlySG=%s' % ','.join(sorted(a - b)[:25]))
    log('onlyManny=%s' % ','.join(sorted(b - a)[:25]))
    core = ['root','pelvis','spine_01','spine_02','spine_03','clavicle_l','upperarm_l',
            'lowerarm_l','hand_l','thigh_l','calf_l','foot_l','head','neck']
    log('CORE=%s' % ','.join('%s:%s' % (c, c in a) for c in core))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_schoolgirl_rig3_result.txt", _L)
except Exception:
    pass
