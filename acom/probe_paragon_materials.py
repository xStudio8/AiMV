# -*- coding: utf-8 -*-
"""探测 5 个 Paragon 官方角色主材质的真实参数与贴图通道（黄金标准硬数据）。只读。"""
import unreal
MARK = '===ACOM_PGM==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary

# 每个角色取 skin / body / hair 三类代表材质（路径来自子代理实测）
PROBES = [
    # Phase - Parent+MIC 体系
    '/Game/Characters/PBR/ParagonPhase/Characters/Heroes/Phase/Materials/Parent/M_Phase_body_head',
    '/Game/Characters/PBR/ParagonPhase/Characters/Heroes/Phase/Materials/MIC_Phase_body_head',
    # Shinbi
    '/Game/Characters/PBR/ParagonShinbi/Characters/Heroes/Shinbi/Materials/M_Shinbi_Skin_update',
    # Sparrow - 分件 M + MF
    '/Game/Characters/PBR/ParagonSparrow/Characters/Heroes/Sparrow/Materials/M_Sparrow_Torso_Arms',
    '/Game/Characters/PBR/ParagonSparrow/Characters/Heroes/Sparrow/Materials/M_Feather',
    # Wukong
    '/Game/Characters/PBR/ParagonSunWukong/Characters/Heroes/Wukong/Materials/M_Wukong_Body',
    # Wraith - 纯 M
    '/Game/Characters/PBR/ParagonWraith/Characters/Heroes/Wraith/Materials/M_Wraith_Upperbody',
]

def safe_names(fn, obj):
    try:
        return [str(n) for n in fn(obj)]
    except Exception:
        return []

def dump_mat(path):
    m = eal.load_asset(path)
    if not m:
        log('MISSING %s' % path)
        return
    cls = m.get_class().get_name()
    log('--- %s cls=%s ---' % (path.rsplit('/', 1)[-1], cls))
    sc = safe_names(mel.get_scalar_parameter_names, m)
    vc = safe_names(mel.get_vector_parameter_names, m)
    tx = safe_names(mel.get_texture_parameter_names, m)
    sw = safe_names(mel.get_static_switch_parameter_names, m)
    log('  scalar(%d)=%s' % (len(sc), ','.join(sc[:20])))
    log('  vector(%d)=%s' % (len(vc), ','.join(vc[:15])))
    log('  texture(%d)=%s' % (len(tx), ','.join(tx[:20])))
    log('  switch(%d)=%s' % (len(sw), ','.join(sw[:20])))

for p in PROBES:
    dump_mat(p)
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_paragon_materials_result.txt", _L)
except Exception:
    pass
