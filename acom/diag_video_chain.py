# -*- coding: utf-8 -*-
"""只读诊断视频墙链路：FileMediaSource路径 → MediaBundle → Input3赋值。"""
import unreal

MARK = '===ACOM_VC==='
def log(s): print(MARK + ' ' + str(s))

# 1) FileMediaSource 路径
log('--- 1. FileMediaSource ---')
fms = unreal.EditorAssetLibrary.load_asset('/Game/Movies/MS_UDE_Dance')
if fms:
    for meth in ('get_file_path', 'get_url'):
        try:
            log('  %s = %s' % (meth, getattr(fms, meth)()))
        except Exception as e:
            log('  %s err %s' % (meth, str(e)[:60]))
    # 平台路径
    for p in ('file_path', 'relative_path'):
        try:
            log('  prop.%s = %s' % (p, fms.get_editor_property(p)))
        except Exception:
            pass
else:
    log('  FMS NOT FOUND')

# 2) MediaBundle
log('--- 2. MediaBundle ---')
mb = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_UDE')
if mb:
    for p in ('media_source', 'source'):
        try:
            v = mb.get_editor_property(p)
            log('  %s = %s (%s)' % (p, v.get_name() if v else None, v.get_class().get_name() if v else '-'))
        except Exception as e:
            log('  %s err %s' % (p, str(e)[:60]))
else:
    log('  MediaBundle NOT FOUND')

# 3) 关卡里 Input3 的媒体包
log('--- 3. Input3 ---')
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
found = False
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if a.get_actor_label() == 'VirtualSetMediaInput3':
        found = True
        for p in dir(a):
            if 'bundle' in p.lower() or 'media' in p.lower():
                try:
                    v = a.get_editor_property(p)
                    if v is not None:
                        log('  %s = %s' % (p, v.get_name() if hasattr(v, 'get_name') else str(v)[:50]))
                except Exception:
                    pass
        break
if not found:
    log('  Input3 ACTOR NOT FOUND')

log('DONE')
