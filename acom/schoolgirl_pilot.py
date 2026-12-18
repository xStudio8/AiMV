# -*- coding: utf-8 -*-
"""试点(仅烘焙): 用已建好的 RTG_Beta_To_SchoolGirl 烘焙 Anim_Beta_FAB_Idle 到 Beta_SG/ 并落盘验证。"""
import unreal

MARK = '===ACOM_SG_PILOT==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
SG_MESH = '/Game/SchoolGirl/Mesh/SK_SchoolGirl_CasualOutfit'
RTG_PATH = '/Game/Characters/Rig/ACOM/RTG_Beta_To_SchoolGirl'
BETA_MESH = '/Game/AnimationSample/Assets/characters/ch_beta_ue/Rigs/Beta_SK'
IDLE_ANIM = '/Game/AnimationSample/Episodes/Welcome_Idles/Anim_Beta_FAB_Idle'
OUT_DIR = '/Game/Characters/Motions/Retargeted_AnimationSample/Beta_SG'

idle_data = eal.find_asset_data(IDLE_ANIM)
if not idle_data:
    log('FAIL find_asset_data %s' % IDLE_ANIM)
    raise SystemExit(1)
if not eal.does_directory_exist(OUT_DIR):
    eal.make_directory(OUT_DIR)
inputs = unreal.IKRetargetBatchOperationInputs()
inputs.assets_to_retarget = [idle_data]
inputs.source_mesh = eal.load_asset(BETA_MESH)
inputs.target_mesh = eal.load_asset(SG_MESH)
inputs.ik_retarget_asset = eal.load_asset(RTG_PATH)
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

# 验证: 从磁盘重新加载并检查运动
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
