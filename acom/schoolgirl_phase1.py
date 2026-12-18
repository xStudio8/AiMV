# -*- coding: utf-8 -*-
"""阶段1: 建 SchoolGirl 目标端 IKRig + RTG_Beta_To_SchoolGirl, 并用 Anim_Beta_FAB_Idle 试点验证。

只读部分: SchoolGirl 骨架链完整性报告。
创建部分: /Game/Characters/Rig/ACOM/IKR_SchoolGirl + RTG_Beta_To_SchoolGirl。
试点: Anim_Beta_FAB_Idle -> /Game/Characters/Motions/Retargeted_AnimationSample/Beta_SG/ 。
"""
import unreal

MARK = '===ACOM_SG_P1==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
SG_MESH = '/Game/SchoolGirl/Mesh/SK_SchoolGirl_CasualOutfit'
SG_IKRIG = '/Game/Characters/Rig/ACOM/IKR_SchoolGirl'
RTG_PATH = '/Game/Characters/Rig/ACOM/RTG_Beta_To_SchoolGirl'
BETA_MESH = '/Game/AnimationSample/Assets/characters/ch_beta_ue/Rigs/Beta_SK'
BETA_IKRIG = '/Game/Characters/Rig/ACOM/IKR_Beta'
IDLE_ANIM = '/Game/AnimationSample/Episodes/Welcome_Idles/Anim_Beta_FAB_Idle'
OUT_DIR = '/Game/Characters/Motions/Retargeted_AnimationSample/Beta_SG'

# Manny 命名的 10 条链 (start, end)
CHAINS = [
    ('Root', 'pelvis', 'pelvis'),
    ('Spine', 'spine_01', 'spine_03'),
    ('Neck', 'neck_01', 'neck_01'),
    ('Head', 'neck_01', 'head'),
    ('LeftClavicle', 'clavicle_l', 'clavicle_l'),
    ('LeftArm', 'upperarm_l', 'hand_l'),
    ('RightClavicle', 'clavicle_r', 'clavicle_r'),
    ('RightArm', 'upperarm_r', 'hand_r'),
    ('LeftLeg', 'thigh_l', 'foot_l'),
    ('RightLeg', 'thigh_r', 'foot_r'),
]

def create_asset(path, cls):
    name = path.rsplit('/', 1)[-1]
    pkg = path.rsplit('/', 1)[0]
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    factories = [None]
    for attr in dir(unreal):
        if 'Factory' in attr and cls.static_class().get_name().lower().replace('definition', '') in attr.lower():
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

# ---------- 1. SchoolGirl 骨架链检查（UE5.8 无枚举 API, 用建链验证）----------
mesh = eal.load_asset(SG_MESH)
if not mesh:
    log('FAIL load %s' % SG_MESH)
    raise SystemExit(1)
log('SG mesh loaded: %s' % mesh.get_path_name())

# ---------- 2. 建 IKR_SchoolGirl ----------
rig = eal.load_asset(SG_IKRIG) or create_asset(SG_IKRIG, unreal.IKRigDefinition)
if not rig:
    log('FAIL create IKRig %s' % SG_IKRIG)
    raise SystemExit(1)
ctl = unreal.IKRigController.get_controller(rig)
ctl.set_skeletal_mesh(mesh)
existing = [str(c.get_editor_property('chain_name')) for c in ctl.get_retarget_chains()]
if sorted(existing) != sorted(c[0] for c in CHAINS):
    for name in existing:
        try:
            ctl.remove_retarget_chain(name)
        except Exception:
            pass
    chain_errors = []
    for name, s, e in CHAINS:
        try:
            ctl.add_retarget_chain(name, s, e, '')  # UE5.8 四参, goal 传空; 骨名无效会抛异常
        except Exception as err:
            chain_errors.append('%s(%s->%s): %s' % (name, s, e, str(err)[:80]))
    if chain_errors:
        log('FAIL chain build: %s' % chain_errors)
        raise SystemExit(1)
ctl.set_retarget_root('pelvis')
eal.save_asset(SG_IKRIG, only_if_is_dirty=False)
log('IKR_SchoolGirl ready, chains=%d' % len(ctl.get_retarget_chains()))

# ---------- 3. 建 RTG_Beta_To_SchoolGirl ----------
rtg = eal.load_asset(RTG_PATH) or create_asset(RTG_PATH, unreal.IKRetargeter)
if not rtg:
    log('FAIL create RTG %s' % RTG_PATH)
    raise SystemExit(1)
rtg.set_editor_property('source_ik_rig_asset', eal.load_asset(BETA_IKRIG))
rtg.set_editor_property('target_ik_rig_asset', eal.load_asset(SG_IKRIG))
rctl = unreal.IKRetargeterController.get_controller(rtg)
if rctl.get_num_retarget_ops() == 0:
    rctl.add_default_ops()
bad = []
for name, _, _ in CHAINS:
    try:
        rctl.set_source_chain(name, name)
        rctl.set_target_chain(name, name)
    except Exception as e:
        bad.append('%s: %s' % (name, str(e)[:60]))
log('RTG ops=%d bad=%s' % (rctl.get_num_retarget_ops(), bad))
eal.save_asset(RTG_PATH, only_if_is_dirty=False)

# ---------- 4. 试点: 烘焙 Anim_Beta_FAB_Idle ----------
idle = eal.load_asset(IDLE_ANIM)
if not idle:
    log('FAIL load %s' % IDLE_ANIM)
    raise SystemExit(1)
if not eal.does_directory_exist(OUT_DIR):
    eal.make_directory(OUT_DIR)
# UE5.8: assets_to_retarget 需要 AssetData 列表, 不能直接传 AnimSequence 对象
idle_data = eal.find_asset_data(IDLE_ANIM)
if not idle_data:
    log('FAIL get_asset_data %s' % IDLE_ANIM)
    raise SystemExit(1)
inputs = unreal.IKRetargetBatchOperationInputs()
inputs.assets_to_retarget = [idle_data]
inputs.source_mesh = eal.load_asset(BETA_MESH)
inputs.target_mesh = mesh
inputs.ik_retarget_asset = eal.load_asset(RTG_PATH)
inputs.target_path = OUT_DIR
inputs.set_editor_property('overwrite_existing_files', True)
made = list(unreal.IKRetargetBatchOperation.run_batch_retarget(inputs))
log('PILOT made=%d' % len(made))
# 落盘: batch 产物在内存包里, 不 save 会消失
for a in made:
    try:
        eal.save_asset(str(a.package_name), only_if_is_dirty=False)
    except Exception as e:
        log('WARN save %s: %s' % (a.package_name, str(e)[:60]))

# ---------- 5. 验证: 非静止 + 四肢运动 ----------
al = unreal.AnimationLibrary
for a in made:
    obj = eal.load_asset(str(a.package_name))
    names = [str(x) for x in al.get_animation_track_names(obj)]
    samples = [0.0, 0.8, 1.6]
    moving = 0
    limbs = {}
    for bn in names:
        vals = []
        for t in samples:
            try:
                tr = al.get_bone_pose_for_time(obj, bn, t, False)
                r = tr.get_editor_property('rotation')
                vals.append((r.x, r.y, r.z, r.w))
            except Exception:
                break
        if len(vals) == len(samples):
            d = max(sum(abs(v[k] - vals[0][k]) for k in range(4)) for v in vals[1:])
            if bn in ('head', 'hand_l', 'hand_r', 'foot_l', 'foot_r'):
                limbs[bn] = round(d, 4)
            if d > 0.001:
                moving += 1
    log('VERIFY %s tracks=%d moving=%d limbs=%s %s' % (
        a.package_name, len(names), moving, limbs, 'OK' if moving else 'STATIC!'))
log('DONE')
