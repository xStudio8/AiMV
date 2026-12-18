# -*- coding: utf-8 -*-
"""诊断 Input3.content_bundle_guid 是否指向 VideoBundle_UDE。"""
import unreal

MARK = '===ACOM_BG==='
def log(s): print(MARK + ' ' + str(s))

# 1) VideoBundle_UDE 的 GUID
mb = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_UDE')
mb_guid = None
if mb:
    try:
        g = mb.get_editor_property('asset_import_data')
        if g:
            mb_guid = str(g.get_editor_property('source_file_timestamp')) if False else None
    except Exception:
        pass
    # 资产本身的 package guid / asset registry id
    try:
        log('mb.get_path_name = ' + mb.get_path_name())
    except Exception:
        pass
    # AssetRegistry 拿 AssetId
    try:
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        ad = ar.get_asset_by_object_path(unreal.Name('/Game/VirtualSet/Media/VideoBundle_UDE.VideoBundle_UDE'))
        aid = ad.get_editor_property('asset_id')
        mb_guid = str(aid)
        log('VideoBundle_UDE AssetId = ' + mb_guid)
    except Exception as e:
        log('AssetId err ' + str(e)[:80])

# 2) Input3 的 content_bundle_guid（用 export_text 拿真实值）
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if a.get_actor_label() == 'VirtualSetMediaInput3':
        g = a.get_editor_property('content_bundle_guid')
        try:
            log('Input3.content_bundle_guid.export_text = ' + g.export_text())
        except Exception:
            log('Input3.guid str = ' + str(g))
        # 列出所有 content/bundle 相关属性
        for p in dir(a):
            if 'content' in p.lower() or 'bundle' in p.lower() or 'guid' in p.lower():
                try:
                    v = a.get_editor_property(p)
                    if v is not None:
                        try:
                            vs = v.export_text()
                        except Exception:
                            vs = str(v)[:60]
                        log('  %s = %s' % (p, vs))
                except Exception:
                    pass
        break
log('DONE')
