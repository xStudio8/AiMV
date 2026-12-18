import unreal

MAIN_SEQ = '/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit'
MARK = '===ACOM_SHOT==='

_L = []

def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

def fr_range(section):
    try:
        r = section.get_range()
        return str(r.get_start_frame()) + '..' + str(r.get_end_frame())
    except Exception:
        return '?'

def sec_label(section):
    # 尝试拿子物体/相机绑定
    out = []
    for prop in ('get_sequence', 'get_camera_binding_id', 'get_binding_id'):
        try:
            v = getattr(section, prop)()
            if v:
                out.append(prop + '=' + str(v)[:60])
        except Exception:
            pass
    return ','.join(out)

log('START')
main = unreal.load_asset(MAIN_SEQ)
if main is None:
    log('NOT FOUND')
else:
    for t in main.get_tracks():
        tn = t.get_class().get_name()
        log('TRACK ' + tn)
        if 'CinematicShot' in tn:
            for i, sec in enumerate(t.get_sections()):
                log('  SHOT %02d  range=[%s]  %s' % (i, fr_range(sec), sec_label(sec)))
log('DONE')

try:
    import acom_common as _ac
    _ac.write_report(__file__, "diagnose_shots_result.txt", _L)
except Exception:
    pass
