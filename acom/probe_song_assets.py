# -*- coding: utf-8 -*-
"""探测每首歌的音乐资产时长与 Master 序列帧数，为渲染 manifest 提供准确数据。只读。"""
import unreal
MARK = '===ACOM_SONG==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))
eal = unreal.EditorAssetLibrary

SONGS = [
    ('彩虹节拍', '/Game/MV/Music/彩虹节拍音频',
     ['/Game/MV/Sequences/彩虹节拍/MV_Master', '/Game/MV/Sequences/彩虹节拍/Sections/MV_Master_lanruo']),
    ('最初的声音', '/Game/MV/Music/最初的声音音频',
     ['/Game/MV/FirstSound/Sequences/FIRST_Master']),
    ('最初的翅膀', '/Game/MV/Music/最初的翅膀音频',
     ['/Game/MV/Sequences/最初的翅膀/Sections/MV_Master_Fritia']),
    ('秦王破阵歌', '/Game/MV/Music/秦王破阵歌音频',
     ['/Game/MV/Sequences/秦王破阵歌/Sections/MV_Master_Fritia']),
    ('青云之恋', '/Game/MV/Music/青云之恋音频',
     ['/Game/MV/Sequences/青云之恋/Sections/MV_Master_Fritia']),
    ('书剑长歌', '/Game/MV/Music/书剑长歌/书剑长歌_书生志', []),
]

for name, music, seqs in SONGS:
    m = eal.load_asset(music)
    if m:
        try:
            dur = float(m.get_editor_property('duration'))
        except Exception as e:
            dur = -1
        log('SONG %s music=OK dur=%.2fs frames@30=%d cls=%s' % (
            name, dur, int(dur * 30), m.get_class().get_name()))
    else:
        log('SONG %s music=MISSING %s' % (name, music))
    for s in seqs:
        seq = eal.load_asset(s)
        if not seq:
            log('  SEQ MISSING %s' % s)
            continue
        try:
            fr = seq.get_playback_end()
        except Exception:
            fr = -1
        try:
            fps = seq.get_editor_property('display_rate')
            fps_s = '%s/%s' % (fps.numerator, fps.denominator)
        except Exception:
            fps_s = '?'
        log('  SEQ %s frames=%s fps=%s' % (s.rsplit('/', 1)[-1], fr, fps_s))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_song_assets_result.txt", _L)
except Exception:
    pass
