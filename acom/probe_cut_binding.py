# -*- coding: utf-8 -*-
"""探测正确的 CameraCut binding 设置方式（对比 Intro_Beta 成功案例）。"""
import unreal

MARK = '===ACOM_CUTB==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

SEQX = unreal.MovieSceneSequenceExtensions

# 1. 读 Intro_Beta 主序列的 CameraCut section binding（成功案例）
log('--- Intro_Beta CameraCut 成功案例 ---')
seq = unreal.EditorAssetLibrary.load_asset('/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit')
if seq:
    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    log('cut tracks=' + str(len(cuts)))
    if cuts:
        secs = cuts[0].get_sections()
        log('sections=' + str(len(secs)))
        for s in secs[:2]:
            try:
                bid = s.get_camera_binding_id()
                log('  sec binding repr=' + str(bid))
                # 读内部字段
                for p in ('binding_id', 'guid', 'binding_name'):
                    try:
                        log('    .' + p + '=' + str(bid.get_editor_property(p)))
                    except Exception:
                        pass
            except Exception as e:
                log('  binding err ' + str(e)[:80])
    # 读它的 bindings
    log('--- bindings ---')
    for b in SEQX.get_bindings(seq)[:5]:
        try:
            log('  ' + str(b.get_name()) + ' id=' + str(b.get_editor_property('binding_id')))
        except Exception:
            pass

# 2. FIRST_Master 的 binding（失败案例对比）
log('--- FIRST_Master 失败案例 ---')
seq2 = unreal.EditorAssetLibrary.load_asset('/Game/MV/FirstSound/Sequences/FIRST_Master')
if seq2:
    cuts2 = SEQX.find_tracks_by_type(seq2, unreal.MovieSceneCameraCutTrack)
    if cuts2:
        sec2 = cuts2[0].get_sections()[0]
        bid = sec2.get_camera_binding_id()
        log('  sec binding repr=' + str(bid))
        for p in ('binding_id', 'guid'):
            try: log('    .' + p + '=' + str(bid.get_editor_property(p)))
            except Exception: pass
    for b in SEQX.get_bindings(seq2):
        if 'FS_Cam_01' in str(b.get_name()):
            log('  FS_Cam_01 binding id=' + str(b.get_editor_property('binding_id')))

# 3. 探测正确的设置 API
log('--- set_camera_binding_id 探测 ---')
sec = cuts2[0].get_sections()[0] if (seq2 and cuts2) else None
if sec:
    log('  methods: ' + str([m for m in dir(sec) if 'binding' in m.lower() or 'camera' in m.lower()][:20]))
    # 尝试 MovieSceneObjectBindingID 的正确构造
    log('  MovieSceneObjectBindingID methods: ' + str([m for m in dir(unreal.MovieSceneObjectBindingID) if not m.startswith('_')][:30]))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_cut_binding_result.txt", _L)
except Exception:
    pass
