# -*- coding: utf-8 -*-
"""完整播放 Intro_Beta 主序列（含全部 23 镜头，0..1928 帧）。

在带界面的编辑器里执行（不能用 -NullRHI 无头跑，播放需要视口）：
  Output Log 切到 Python 标签，输入：
    py exec(open(r'<MV>/acom/play_full_sequence.py').read())
"""
import unreal

SEQ = '/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit'
MARK = '===ACOM_PLAY==='

def log(s):
    print(MARK + ' ' + str(s))

seq = unreal.load_asset(SEQ)
if seq is None:
    log('NOT FOUND ' + SEQ)
else:
    # 1) 确保播放范围满全程（0..1928），防止被误设成某个子镜头段
    try:
        r = seq.get_playback_range()
        s, e = r.get_start_frame(), r.get_end_frame()
        log('原播放范围: ' + str(s) + '..' + str(e))
        if s != 0 or e < 1928:
            try:
                nr = unreal.MovieSceneFrameRange()
                nr.set_start_frame(0)
                nr.set_end_frame(1928)
                seq.set_playback_range(nr)
                log('已重设播放范围为 0..1928')
            except Exception as ex:
                log('重设范围失败(可手动在Sequencer设置): ' + str(ex))
    except Exception as ex:
        log('读取播放范围失败: ' + str(ex))

    # 2) 打开主序列到 Sequencer
    try:
        subsys = unreal.get_editor_subsystem(unreal.LevelSequenceEditorSubsystem)
        if subsys:
            subsys.open_sequence(seq)
            log('已在 Sequencer 打开主序列')
        else:
            log('无法获取 LevelSequenceEditorSubsystem')
    except Exception as ex:
        log('open_sequence 失败: ' + str(ex))

    # 3) 播放头归零并播放（不同版本 API 名称不同，逐个兼容）
    subsys = None
    try:
        subsys = unreal.get_editor_subsystem(unreal.LevelSequenceEditorSubsystem)
    except Exception:
        pass
    if subsys:
        for meth in ('set_current_time', 'set_playback_position'):
            try:
                getattr(subsys, meth)(0.0)
                log('播放头归零 via ' + meth)
                break
            except Exception:
                pass
        for meth in ('play',):
            try:
                getattr(subsys, meth)()
                log('开始播放 via ' + meth)
                break
            except Exception as ex:
                log('自动播放 API 不可用(' + meth + '), 请在 Sequencer 按空格播放')
    log('若未自动播放：请确认 Sequencer 里是主序列 Intro_Beta_Edit，按空格。全程 0..1928 帧 / 80.3 秒。')
log('DONE')
