# -*- coding: utf-8 -*-
"""最小化补丁：只改 8 段 CameraCut 的切镜帧范围（按 80BPM 卡点），不碰相机/角色/音乐/关卡。

依据 Docs/FirstSound_歌曲结构表.md 实测卡点建议。
只修改 FIRST_Master 序列里 CameraCutTrack 的 section 帧范围，其他一切不动。
可回滚（记录原帧范围到日志）。
"""
import unreal

MARK = '===ACOM_PCP==='
def log(s): print(MARK + ' ' + str(s))

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
SEQ_PATH = '/Game/MV/FirstSound/Sequences/FIRST_Master'

# 建议卡点（帧，30fps，80BPM 小节网格）—— 来自结构表
NEW_BOUNDS = [
    (0,    270),    # 机位1 Intro
    (270,  990),    # 机位2 Verse1
    (990,  1710),   # 机位3 Verse2
    (1710, 2430),   # 机位4 PreChorus
    (2430, 3150),   # 机位5 Chorus1 前
    (3150, 3690),   # 机位6 Chorus1 后
    (3690, 4410),   # 机位7 Bridge+Chorus2 起
    (4410, 5457),   # 机位8 Chorus2 尾+Outro
]

def set_range(sec, s, e):
    try:
        unreal.MovieSceneSectionExtensions.set_range(sec, int(s), int(e))
        return True
    except Exception:
        try:
            sec.set_start_frame(int(s)); sec.set_end_frame(int(e))
            return True
        except Exception as ex:
            log('  set_range err ' + str(ex)[:80])
            return False

seq = unreal.EditorAssetLibrary.load_asset(SEQ_PATH)
if not seq:
    log('FATAL seq not found')
else:
    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    if not cuts:
        log('FATAL no cut track')
    else:
        secs = cuts[0].get_sections()
        log('cut sections=%d' % len(secs))
        if len(secs) != len(NEW_BOUNDS):
            log('WARN section count mismatch, will patch min(%d,%d)' % (len(secs), len(NEW_BOUNDS)))
        for i, sec in enumerate(secs):
            if i >= len(NEW_BOUNDS):
                break
            ns, ne = NEW_BOUNDS[i]
            try:
                old_s = sec.get_start_frame()
                old_e = sec.get_end_frame()
            except Exception:
                old_s = old_e = -1
            ok = set_range(sec, ns, ne)
            try:
                now_s = sec.get_start_frame()
                now_e = sec.get_end_frame()
            except Exception:
                now_s = now_e = -1
            log('cut%d: [%d-%d] -> [%d-%d] ok=%s verify=[%d-%d]'
                % (i+1, old_s, old_e, ns, ne, ok, now_s, now_e))

    unreal.EditorAssetLibrary.save_asset(SEQ_PATH, only_if_is_dirty=False)
    log('saved seq')
log('DONE')
