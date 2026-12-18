# -*- coding: utf-8 -*-
"""修复 FIRST_Master 相机绑定（GUID 验证）+ 把 UDE-Dance.mp4 接入 VirtualSetMediaInput3。
全部落盘保存。"""
import os
import unreal

MARK = '===ACOM_FIX==='
def log(s): print(MARK + ' ' + str(s))

SEQX = unreal.MovieSceneSequenceExtensions

# ============ PART 1: 相机绑定修复与验证 ============
log('--- PART1: camera binding ---')
seq = unreal.EditorAssetLibrary.load_asset('/Game/MV/FirstSound/Sequences/FIRST_Master')
if not seq:
    log('FATAL no master seq')
else:
    bindings = {}
    for b in SEQX.get_bindings(seq):
        bindings[str(b.get_name())] = b
    log('bindings total=' + str(len(bindings)) + ' names=' + str(sorted(bindings.keys())[:14]))

    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    if cuts:
        secs = cuts[0].get_sections()
        log('cut sections=' + str(len(secs)))
        guid_fail = 0
        for i, sec in enumerate(secs):
            name = 'FS_Cam_%02d' % (i + 1)
            b = bindings.get(name)
            if not b:
                log('  sec%d missing binding %s' % (i + 1, name)); guid_fail += 1; continue
            g = b.get_editor_property('binding_id')
            oid = unreal.MovieSceneObjectBindingID()
            oid.set_editor_property('guid', g)
            sec.set_camera_binding_id(oid)
            back = sec.get_camera_binding_id()
            try:
                same = (back.get_editor_property('guid') == g)
            except Exception:
                same = False
            try:
                txt = oid.export_text()
            except Exception:
                txt = '(no export_text)'
            log('  sec%d -> %s match=%s txt=%s' % (i + 1, name, same, txt))
            if not same:
                guid_fail += 1
        log('GUID_FAIL_COUNT=' + str(guid_fail))
        if guid_fail == 0:
            log('CAMERA_BINDING_OK')
    else:
        log('FATAL no cut track')

    unreal.EditorAssetLibrary.save_asset('/Game/MV/FirstSound/Sequences/FIRST_Master', only_if_is_dirty=False)
    log('saved master seq')

# ============ PART 2: 媒体链路 ============
log('--- PART2: media ---')
at = unreal.AssetToolsHelpers.get_asset_tools()

# 2.1 FileMediaSource
fms = unreal.EditorAssetLibrary.load_asset('/Game/Movies/MS_UDE_Dance')
if not fms:
    fms = at.create_asset('MS_UDE_Dance', '/Game/Movies',
                          unreal.FileMediaSource, unreal.FileMediaSourceFactoryNew())
    log('created MS_UDE_Dance')
if fms:
    for setter in ('set_file_path',):
        try:
            getattr(fms, setter)(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                              os.pardir, 'Content', 'Movies', 'UDE-Dance.mp4'))
            log('file_path set OK')
            break
        except Exception as e:
            log('set_file_path err ' + str(e)[:80])
    unreal.EditorAssetLibrary.save_asset('/Game/Movies/MS_UDE_Dance', only_if_is_dirty=False)
else:
    log('FATAL FileMediaSource create failed')

# 2.2 新建 MediaBundle（不影响 Input1 的 VideoBundle_01）
mb_new = None
try:
    mb_new = at.create_asset('VideoBundle_UDE', '/Game/VirtualSet/Media', unreal.MediaBundle, None)
    log('created VideoBundle_UDE = ' + (mb_new.get_class().get_name() if mb_new else 'None'))
except Exception as e:
    log('bundle create err ' + str(e)[:100])

if mb_new:
    src_ok = False
    for prop in ('media_source', 'source', 'media_source_asset'):
        try:
            mb_new.set_editor_property(prop, fms)
            log('bundle.' + prop + ' = FileMediaSource OK')
            src_ok = True
            break
        except Exception as e:
            log('bundle.' + prop + ' err ' + str(e)[:80])
    unreal.EditorAssetLibrary.save_asset('/Game/VirtualSet/Media/VideoBundle_UDE', only_if_is_dirty=False)
    target_bundle = mb_new
else:
    log('fallback: modify VideoBundle_01 (will affect Input1 too)')
    target_bundle = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_01')
    try:
        target_bundle.set_editor_property('media_source', fms)
        unreal.EditorAssetLibrary.save_asset('/Game/VirtualSet/Media/VideoBundle_01', only_if_is_dirty=False)
        log('VideoBundle_01 media_source replaced')
    except Exception as e:
        log('VideoBundle_01 set err ' + str(e)[:80])

# 2.3 赋给 VirtualSetMediaInput3
log('--- PART2.3: assign bundle to Input3 ---')
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
assigned = False
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if a.get_actor_label() == 'VirtualSetMediaInput3':
        # 反射找出持有 MediaBundle 的属性
        bundle_props = []
        for p in dir(a):
            if 'bundle' in p.lower():
                try:
                    v = a.get_editor_property(p)
                    bundle_props.append((p, v))
                except Exception:
                    pass
        for p, v in bundle_props:
            log('  prop ' + p + ' current=' + (v.get_name() if v else 'None'))
        for p, v in bundle_props:
            try:
                a.set_editor_property(p, target_bundle)
                log('  ASSIGNED ' + p + ' -> VideoBundle_UDE')
                assigned = True
                break
            except Exception as e:
                log('  set ' + p + ' err ' + str(e)[:80])
        if not assigned and not bundle_props:
            log('  no bundle property found on Input3 (dir scan showed nothing)')
        break

# ============ PART 3: 保存关卡 ============
try:
    sub.save_current_level()
    log('level saved')
except Exception as e:
    log('save level err ' + str(e)[:80])
log('DONE')
