# -*- coding: utf-8 -*-
"""探测 possessable→spawnable 的轨道迁移 API。只读。"""
import unreal
MARK = '===ACOM_MIG==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

SEQX = unreal.MovieSceneSequenceExtensions
allapis = [m for m in dir(SEQX) if not m.startswith('_')]
log('ALL SEQX APIs=%s' % allapis)

# SequencerTools / LevelSequenceEditorBlueprintLibrary 里找 migrate/convert
for cls_name in ('MovieSceneBindingProxy', 'LevelSequenceEditorBlueprintLibrary',
                 'MovieSceneSequenceExtensions'):
    cls = getattr(unreal, cls_name, None)
    if cls:
        apis = [m for m in dir(cls) if any(k in m.lower() for k in
                ('migrat','convert','spawn','binding','replace','possess'))]
        log('%s APIs=%s' % (cls_name, apis))

# 检查 binding proxy 的属性
b = None
seq = unreal.EditorAssetLibrary.load_asset('/Game/MetaHuman/Sequencer/MetaHumanSample_Sequence')
binds = seq.get_bindings()
if binds:
    bp = binds[0]
    log('binding proxy type=%s' % type(bp).__name__)
    log('binding proxy attrs=%s' % [m for m in dir(bp) if not m.startswith('_')][:40])
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_migrate_api_result.txt", _L)
except Exception:
    pass
