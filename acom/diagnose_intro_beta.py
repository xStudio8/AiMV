import unreal

MAIN_SEQ = '/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit'
MARK = '===ACOM_DIAG==='

_L = []

def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

visited = set()

def inspect_sequence(seq, depth):
    try:
        path = seq.get_path_name()
    except Exception:
        path = '?'
    if path in visited:
        log('  ' * depth + '[cycle skip] ' + seq.get_name())
        return
    visited.add(path)

    log('  ' * depth + 'SEQ: ' + seq.get_name() + ' (' + seq.get_class().get_name() + ')')
    try:
        fr = seq.get_display_rate()
        log('  ' * depth + '  frame_rate=' + str(fr))
    except Exception as e:
        log('  ' * depth + '  framerate err ' + str(e))

    # 直接绑定
    try:
        for p in seq.get_possessables():
            try:
                nm = str(p.get_display_name())
            except Exception:
                nm = '?'
            try:
                obj = p.get_bound_object()
                cls = obj.get_class().get_name() if obj else 'NO-WORLD'
            except Exception:
                cls = '?'
            log('  ' * depth + '  POSS: ' + nm + ' [' + cls + ']')
    except Exception as e:
        log('  ' * depth + '  possessables err ' + str(e))

    try:
        for s in seq.get_spawnables():
            try:
                tmpl = s.get_object_template()
                cls = tmpl.get_class().get_name() if tmpl else '?'
            except Exception:
                cls = '?'
            log('  ' * depth + '  SPAWN: ' + str(s.get_display_name()) + ' [' + cls + ']')
    except Exception as e:
        log('  ' * depth + '  spawnables err ' + str(e))

    # Master tracks
    try:
        for t in seq.get_tracks():
            tn = t.get_class().get_name()
            nsec = len(t.get_sections())
            log('  ' * depth + '  TRACK: ' + tn + ' sections=' + str(nsec))
            # 子序列轨道 -> 递归（CinematicShot / Sub 都算）
            if 'Sub' in tn or 'CinematicShot' in tn:
                for si, sec in enumerate(t.get_sections()):
                    sub = None
                    # 方式1: get_sequence()
                    for meth in ('get_sequence',):
                        try:
                            sub = getattr(sec, meth)()
                            if sub:
                                break
                        except Exception:
                            pass
                    # 方式2: 反射取 sequence 属性
                    if sub is None:
                        for prop in ('sequence', 'Sequence', 'sub_sequence'):
                            try:
                                sub = sec.get_editor_property(prop)
                                if sub:
                                    break
                            except Exception:
                                pass
                    # 方式3: get_path_to_sequence
                    if sub is None:
                        try:
                            p2 = sec.get_path_to_sequence()
                            if p2:
                                sub = unreal.load_asset(str(p2).split("'")[0])
                        except Exception:
                            pass
                    if sub is not None:
                        log('  ' * depth + '    SHOT[' + str(si) + '] -> ' + sub.get_name())
                        inspect_sequence(sub, depth + 1)
                    else:
                        # 打印 section 可反射的属性名，便于下次精确取值
                        try:
                            props = [x for x in dir(sec) if 'sequen' in x.lower()]
                            log('  ' * depth + '    SHOT[' + str(si) + '] sub=NULL props=' + str(props))
                        except Exception:
                            log('  ' * depth + '    SHOT[' + str(si) + '] sub=NULL')
    except Exception as e:
        log('  ' * depth + '  tracks err ' + str(e))

log('START')
main = unreal.load_asset(MAIN_SEQ)
if main is None:
    log('NOT FOUND ' + MAIN_SEQ)
else:
    inspect_sequence(main, 0)
log('DONE')

try:
    import acom_common as _ac
    _ac.write_report(__file__, "diagnose_intro_beta_result.txt", _L)
except Exception:
    pass
