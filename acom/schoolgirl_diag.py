# -*- coding: utf-8 -*-
"""诊断: 打印 IK_Mannequin 链定义明细 + 逐条添加到 SchoolGirl rig 的结果追踪。只读+可重跑。"""
import unreal

MARK = '===ACOM_SG_DIAG==='
def log(s): print(MARK + ' ' + str(s))

eal = unreal.EditorAssetLibrary
MANNY_IKRIG = '/Game/Characters/Mannequins/Rigs/IK_Mannequin'
SG_MESH = '/Game/SchoolGirl/Mesh/SK_SchoolGirl_CasualOutfit'
SG_IKRIG = '/Game/Characters/Rig/ACOM/IKR_SchoolGirl'

# 1. IK_Mannequin 链定义明细
src = eal.load_asset(MANNY_IKRIG)
sctl = unreal.IKRigController.get_controller(src)
log('IK_Mannequin mesh=%s' % sctl.get_skeletal_mesh())
for c in sctl.get_retarget_chains():
    log('  chain name=%s start=%s end=%s goal=%s' % (
        c.get_editor_property('chain_name'), c.get_editor_property('start_bone'),
        c.get_editor_property('end_bone'), c.get_editor_property('ik_goal_name')))
log('IK_Mannequin root=%s' % sctl.get_retarget_root())

# 2. 当前 IKR_SchoolGirl 状态
rig = eal.load_asset(SG_IKRIG)
ctl = unreal.IKRigController.get_controller(rig)
log('SG rig mesh=%s chains=%d' % (ctl.get_skeletal_mesh(), len(ctl.get_retarget_chains())))
for c in ctl.get_retarget_chains():
    log('  sg chain name=%s start=%s end=%s' % (
        c.get_editor_property('chain_name'), c.get_editor_property('start_bone'),
        c.get_editor_property('end_bone')))

# 3. 逐条添加测试 (先清空)
for c in list(ctl.get_retarget_chains()):
    try:
        ctl.remove_retarget_chain(str(c.get_editor_property('chain_name')))
    except Exception:
        pass
ctl.set_skeletal_mesh(eal.load_asset(SG_MESH))
added, failed = 0, []
for c in sctl.get_retarget_chains():
    name = str(c.get_editor_property('chain_name'))
    s = str(c.get_editor_property('start_bone'))
    e = str(c.get_editor_property('end_bone'))
    try:
        ctl.add_retarget_chain(name, s, e, '')
        # 立即数一下
        cnt = len(ctl.get_retarget_chains())
        log('ADD %s (%s->%s) count=%d' % (name, s, e, cnt))
        if cnt == added:
            failed.append(name)
        added = cnt
    except Exception as err:
        failed.append('%s: %s' % (name, str(err)[:60]))
        log('ADDFAIL %s (%s->%s) %s' % (name, s, e, str(err)[:80]))
log('RESULT added=%d failed=%s' % (len(ctl.get_retarget_chains()), failed))

# 4. 保存前校验: 只有链数 >0 才保存
if len(ctl.get_retarget_chains()) > 0:
    eal.save_asset(SG_IKRIG, only_if_is_dirty=False)
    log('SAVED with %d chains' % len(ctl.get_retarget_chains()))
else:
    log('SKIP save (0 chains)')
log('DONE')
