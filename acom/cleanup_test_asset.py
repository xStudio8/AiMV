# -*- coding: utf-8 -*-
"""清理探测过程创建的测试资产，并验证真实序列状态干净。"""
import unreal
MARK = '===ACOM_CL==='
def log(s): print(MARK + ' ' + str(s))
eal = unreal.EditorAssetLibrary

# 删除测试副本
test = '/Game/MetaHuman/Sequencer/_SpawnConvertTest'
if eal.does_asset_exist(test):
    log('delete test asset=%s' % eal.delete_asset(test))
else:
    log('test asset not exist (ok)')

# 验证真实序列状态
real = eal.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
b = list(real.get_bindings())
p = s = 0
for x in b:
    try:
        if x.get_object_template() is not None: s += 1
        else: p += 1
    except Exception:
        p += 1
log('REAL SEQ total=%d possessable=%d spawnable=%d (期望 58/50/8)' % (len(b), p, s))
log('DONE')
