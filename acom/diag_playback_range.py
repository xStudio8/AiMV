import unreal

SEQ = '/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit'
MARK = '===ACOM_RANGE==='

def log(s):
    print(MARK + ' ' + str(s))

log('START')
seq = unreal.load_asset(SEQ)
if seq is None:
    log('NOT FOUND ' + SEQ)
else:
    # 帧率
    try:
        fr = seq.get_display_rate()
        fps = float(fr.numerator) / float(fr.denominator)
        log('FPS=' + str(fps) + '  (' + str(fr.numerator) + '/' + str(fr.denominator) + ')')
    except Exception as e:
        log('fps err ' + str(e))
        fps = 0

    # 播放范围
    try:
        r = seq.get_playback_range()
        s, e = r.get_start_frame(), r.get_end_frame()
        log('PLAYBACK_RANGE frames=[' + str(s) + ' .. ' + str(e) + ']')
        if fps:
            log('PLAYBACK_RANGE seconds=[' + str(round(s/fps, 2)) + ' .. ' + str(round(e/fps, 2)) + ']  DURATION=' + str(round((e-s)/fps, 2)) + 's')
    except Exception as ex:
        log('playback range err ' + str(ex))

    # 各轨道 / section 范围
    for t in seq.get_tracks():
        tn = t.get_class().get_name()
        secs = t.get_sections()
        log('TRACK ' + tn + ' sections=' + str(len(secs)))
        if 'CinematicShot' in tn:
            for i, sec in enumerate(secs):
                info = 'SHOT %02d' % i
                for meth in ('get_start_frame', 'get_end_frame'):
                    try:
                        info += ' ' + meth.replace('get_', '') + '=' + str(getattr(sec, meth)())
                    except Exception:
                        pass
                try:
                    r2 = sec.get_range()
                    info += ' range=' + str(r2.get_start_frame()) + '..' + str(r2.get_end_frame())
                except Exception:
                    pass
                log('  ' + info)
log('DONE')
