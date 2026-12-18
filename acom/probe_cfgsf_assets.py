# -*- coding: utf-8 -*-
"""只读探测：确认 FirstSound 试点所需资产的准确路径与类型。"""
import unreal

MARK = '===ACOM_SF==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

paths = [
    '/Game/MV/Music/最初的声音音频',
    '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516',
    '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim',
    '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Skeleton',
    '/Game/MV/_AnimProbe2/SourMiku-body',
    '/Game/MV/FirstSound',
    '/Game/MV/Maps/MV_Stage',
]
for p in paths:
    exists = unreal.EditorAssetLibrary.does_asset_exist(p)
    log('EXISTS ' + str(exists) + '  ' + p)
    if exists:
        a = unreal.EditorAssetLibrary.load_asset(p)
        if a:
            cls = a.get_class().get_name()
            log('   CLASS=' + cls)
            # 动画时长
            if isinstance(a, unreal.AnimSequence):
                try: log('   LEN_SEC=' + str(a.get_editor_property('sequence_length')))
                except Exception as e: log('   len err ' + str(e))
            # 音频时长
            if 'Sound' in cls:
                try: log('   DUR_SEC=' + str(a.get_editor_property('duration')))
                except Exception as e: log('   dur err ' + str(e))

# 列出 _AnimProbe2 全部资产名，找准确 SkeletalMesh
log('--- _AnimProbe2 资产清单 ---')
try:
    assets = unreal.EditorAssetLibrary.list_assets('/Game/MV/_AnimProbe2', recursive=False)
    for a in assets:
        log('  ' + a)
except Exception as e:
    log('list err ' + str(e))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_cfgsf_assets_result.txt", _L)
except Exception:
    pass
