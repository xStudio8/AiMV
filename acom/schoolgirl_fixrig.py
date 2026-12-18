# -*- coding: utf-8 -*-
"""修复 v2: 从 IK_Mannequin 读取链定义, create_asset 重建 IKR_SchoolGirl(10链), 重建 RTG, 试点烘焙+落盘+验证。"""
import unreal

MARK = '===ACOM_SG_FIX2==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
SG_MESH = '/Game/SchoolGirl/Mesh/SK_SchoolGirl_CasualOutfit'
MANNY_IKRIG = '/Game/Characters/Mannequins/Rigs/IK_Mannequin'
SG_IKRIG = '/Game/Characters/Rig/ACOM/IKR_SchoolGirl'
RTG_PATH = '/Game/Characters/Rig/ACOM/RTG_Beta_To_SchoolGirl'
BETA_MESH = '/Game/AnimationSample/Assets/characters/ch_beta_ue/Rigs/Beta_SK'
BETA_IKRIG = '/Game/Characters/Rig/ACOM/IKR_Beta'
IDLE_ANIM = '/Game/AnimationSample/Episodes/Welcome_Idles/Anim_Beta_FAB_Idle'
OUT_DIR = '/Game/Characters/Motions/Retargeted_AnimationSample/Beta_SG'


def create_asset(path, cls):
    name = path.rsplit('/', 1)[-1]
    pkg = path.rsplit('/', 1)[0]
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    cls_name = cls.static_class().get_name().lower()
    factories = [None]
    for attr in dir(unreal):
        if 'Factory' in attr and cls_name.replace('definition', '') in attr.lower():
            factories.append(getattr(unreal, attr))
    for f in factories:
        try:
            inst = f() if isinstance(f, type) else None
            a = tools.create_asset(name, pkg, cls, inst)
            if a:
                return a
        except Exception:
            continue
    return None


# 1. 从 IK_Mannequin 读链定义 (手工验证过的黄金参考)
src_rig = eal.load_asset(MANNY_IKRIG)
sctl = unreal.IKRigController.get_controller(src_rig)


def bone_ref_name(ref):
    """BoneReference 结构体: 骨名在 bone_name 子属性里 (5.8)。"""
    for prop in ('bone_name', 'name'):
        try:
            v = ref.get_editor_property(prop)
            s = str(v) if v is not None else ''
            if s:
                return s
        except Exception:
            continue
    return ''


chain_defs = []
for c in sctl.get_retarget_chains():
    name = str(c.get_editor_property('chain_name'))
    s = bone_ref_name(c.get_editor_property('start_bone'))
    e = bone_ref_name(c.get_editor_property('end_bone'))
    if s and e:
        chain_defs.append((name, s, e))
    else:
        log('WARN chain %s: 空骨名 (start=%r end=%r)' % (name, s, e))
root_bone = str(sctl.get_retarget_root())
log('IK_Mannequin chains=%d root=%s' % (len(chain_defs), root_bone))
for name, s, e in chain_defs[:10]:
    log('  %s: %s -> %s' % (name, s, e))

# 2. 重建 IKR_SchoolGirl (存在则原地重建链, 避免同名 delete+create 冲突)
mesh = eal.load_asset(SG_MESH)
rig = eal.load_asset(SG_IKRIG)
if rig:
    log('IKR_SchoolGirl exists, rebuilding chains in place')
    ctl = unreal.IKRigController.get_controller(rig)
    for c in list(ctl.get_retarget_chains()):
        try:
            ctl.remove_retarget_chain(str(c.get_editor_property('chain_name')))
        except Exception:
            pass
else:
    rig = create_asset(SG_IKRIG, unreal.IKRigDefinition)
    if not rig:
        log('FAIL create IKR_SchoolGirl')
        raise SystemExit(1)
    ctl = unreal.IKRigController.get_controller(rig)
ctl.set_skeletal_mesh(mesh)
errs = []
for name, s, e in chain_defs:
    try:
        ctl.add_retarget_chain(name, s, e, '')
    except Exception as err:
        errs.append('%s: %s' % (name, str(err)[:60]))
try:
    ctl.set_retarget_root(root_bone)
except Exception as err:
    errs.append('root: %s' % str(err)[:60])
eal.save_asset(SG_IKRIG, only_if_is_dirty=False)
log('IKR_SchoolGirl built chains=%d errs=%s' % (len(ctl.get_retarget_chains()), errs))
if errs:
    log('FAIL chain build errors: %s' % errs)
    raise SystemExit(1)

# 3. 重建 RTG (存在则原地重配置, 避免同名 delete+create 冲突)
rtg = eal.load_asset(RTG_PATH)
if rtg:
    log('RTG exists, reconfiguring in place')
else:
    rtg = create_asset(RTG_PATH, unreal.IKRetargeter)
    if not rtg:
        log('FAIL create RTG')
        raise SystemExit(1)
rtg.set_editor_property('source_ik_rig_asset', eal.load_asset(BETA_IKRIG))
rtg.set_editor_property('target_ik_rig_asset', rig)
rctl = unreal.IKRetargeterController.get_controller(rtg)
rctl.add_default_ops()
eal.save_asset(RTG_PATH, only_if_is_dirty=False)
log('RTG rebuilt ops=%d' % rctl.get_num_retarget_ops())

# 4. 试点烘焙 + 落盘
idle_data = eal.find_asset_data(IDLE_ANIM)
if not idle_data:
    log('FAIL find_asset_data %s' % IDLE_ANIM)
    raise SystemExit(1)
if not eal.does_directory_exist(OUT_DIR):
    eal.make_directory(OUT_DIR)
inputs = unreal.IKRetargetBatchOperationInputs()
inputs.assets_to_retarget = [idle_data]
inputs.source_mesh = eal.load_asset(BETA_MESH)
inputs.target_mesh = mesh
inputs.ik_retarget_asset = rtg
inputs.target_path = OUT_DIR
inputs.set_editor_property('overwrite_existing_files', True)
made = list(unreal.IKRetargetBatchOperation.run_batch_retarget(inputs))
log('PILOT made=%d' % len(made))
for a in made:
    try:
        eal.save_asset(str(a.package_name), only_if_is_dirty=False)
        log('SAVED %s' % a.package_name)
    except Exception as e:
        log('WARN save %s: %s' % (a.package_name, str(e)[:60]))

# 5. 验证: 磁盘重载 + 运动检查
al = unreal.AnimationLibrary
for a in made:
    obj = eal.load_asset(str(a.package_name))
    if obj is None:
        log('VERIFY FAIL reload %s' % a.package_name)
        continue
    names = [str(x) for x in al.get_animation_track_names(obj)]
    moving = 0
    limbs = {}
    for bn in names:
        vals = []
        for t in (0.0, 0.8, 1.6):
            try:
                q = al.get_bone_pose_for_time(obj, bn, t, False).get_editor_property('rotation')
                vals.append((q.x, q.y, q.z, q.w))
            except Exception:
                break
        if len(vals) == 3:
            d = max(sum(abs(v[k] - vals[0][k]) for k in range(4)) for v in vals[1:])
            if bn in ('head', 'hand_l', 'hand_r', 'foot_l', 'foot_r'):
                limbs[bn] = round(d, 4)
            if d > 0.001:
                moving += 1
    log('VERIFY %s tracks=%d moving=%d limbs=%s %s' % (
        a.package_name, len(names), moving, limbs, 'OK' if moving else 'STATIC!'))
log('DONE')
