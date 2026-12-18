# -*- coding: utf-8 -*-
"""探测 SchoolGirl 骨架 vs Manny 骨架 vs GASP 动画引用，判断动画兼容性。只读。"""
import unreal
MARK = '===ACOM_SGR==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

SKELETONS = {
    'SchoolGirl': '/Game/SchoolGirl/Mesh/SK_SchoolGirl_Skeleton',
    'Manny_QS_Demo': '/Game/Animations/QS_MM_Sample/Demo/Characters/Manny/SKM_Manny_Skeleton',
    'Manny_Main': '/Game/Characters/Mannequins/Meshes/SKM_Manny',
}

def bone_names(skel):
    """返回骨骼名列表（用 skeleton 的 bone tree）。"""
    try:
        bones = skel.get_editor_property('bone_tree')
        return [str(b.bone_name) for b in bones]
    except Exception:
        pass
    try:
        bones = skel.get_all_bone_names()
        return [str(b) for b in bones]
    except Exception:
        pass
    return None

def dump_skeleton(label, path):
    skel = eal.load_asset(path)
    if not skel:
        log('%s MISSING %s' % (label, path))
        return None
    cls = skel.get_class().get_name()
    names = bone_names(skel)
    if names is None:
        log('%s cls=%s bone_names=ERR' % (label, cls))
        return None
    log('%s cls=%s bones=%d' % (label, cls, len(names)))
    log('  first30=%s' % ','.join(names[:30]))
    return names

base = None
for label, path in SKELETONS.items():
    n = dump_skeleton(label, path)
    if label == 'SchoolGirl':
        base = n

# GASP 动画实际引用的骨架
log('--- GASP ANIM SKELETON REF ---')
anims = eal.list_assets('/Game/Animations/GASP/Animations', recursive=False)
log('GASP anim count=%d' % len(anims))
for a in anims[:3]:
    path = a.split('.')[0] if '.' in a else a
    obj = eal.load_asset(path)
    if not obj:
        continue
    try:
        sk = obj.get_editor_property('skeleton')
        sk_name = sk.get_name() if sk else 'None'
        sk_path = sk.get_path_name() if sk else ''
    except Exception as e:
        sk_name, sk_path = 'ERR', str(e)[:30]
    log('  ANIM %s skeleton=%s path=%s' % (path.rsplit('/', 1)[-1], sk_name, sk_path))

# SchoolGirl Demo 动画引用骨架
log('--- SCHOOLGIRL DEMO ANIM SKELETON REF ---')
for a in eal.list_assets('/Game/SchoolGirl/Demo/Animations', recursive=False)[:3]:
    path = a.split('.')[0] if '.' in a else a
    obj = eal.load_asset(path)
    if not obj:
        continue
    try:
        sk = obj.get_editor_property('skeleton')
        log('  DEMO %s skeleton=%s' % (path.rsplit('/', 1)[-1], sk.get_name() if sk else 'None'))
    except Exception as e:
        log('  DEMO %s ERR %s' % (path.rsplit('/', 1)[-1], str(e)[:30]))

# 骨骼名集合对比
log('--- BONE NAME OVERLAP (SchoolGirl vs Manny_QS_Demo) ---')
manny = dump_skeleton('Manny_QS_Demo2', SKELETONS['Manny_QS_Demo'])
if base and manny:
    sb, mb = set(base), set(manny)
    log('SchoolGirl=%d Manny=%d common=%d onlySG=%d onlyManny=%d' % (
        len(sb), len(mb), len(sb & mb), len(sb - mb), len(mb - sb)))
    log('onlySchoolGirl(前20)=%s' % ','.join(sorted(sb - mb)[:20]))
    log('onlyManny(前20)=%s' % ','.join(sorted(mb - sb)[:20]))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_schoolgirl_rig_result.txt", _L)
except Exception:
    pass
