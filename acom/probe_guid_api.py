# -*- coding: utf-8 -*-
"""探测：如何拿到 MediaBundle 的 GUID 并写入 Input3.content_bundle_guid。"""
import unreal

MARK = '===ACOM_GA==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

# 1) VideoBundle_01 资产信息
mb = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_01')
log('mb loaded=' + str(mb is not None))
if mb:
    # 尝试各种拿 GUID 的方法
    for meth in ('get_path_name', 'get_name'):
        try:
            log('  %s = %s' % (meth, getattr(mb, meth)()))
        except Exception:
            pass
    # Package / AssetImportData
    for p in ('asset_import_data', 'asset_user_data'):
        try:
            v = mb.get_editor_property(p)
            log('  %s = %s' % (p, str(v)[:80] if v else None))
        except Exception as e:
            log('  %s err %s' % (p, str(e)[:60]))
    # get_asset_registry AssetData 属性
    try:
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        ads = ar.get_assets_by_path('/Game/VirtualSet/Media', recursive=False)
        for ad in ads:
            log('  AssetData name=' + str(ad.asset_name))
            # 列出属性
            for prop in ('package_name', 'asset_name', 'asset_class_path', 'tags_and_values'):
                try:
                    log('    .%s=%s' % (prop, str(ad.get_editor_property(prop))[:100]))
                except Exception:
                    pass
    except Exception as e:
        log('  AssetRegistry err ' + str(e)[:80])

# 2) Input3 的 content_bundle_guid 类型（探测能否 set）
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if a.get_actor_label() == 'VirtualSetMediaInput3':
        g = a.get_editor_property('content_bundle_guid')
        log('guid type=' + str(type(g)) + ' class=' + (g.get_class().get_name() if hasattr(g,'get_class') else '?'))
        log('guid methods=' + str([m for m in dir(g) if not m.startswith('_')][:25]))
        # 尝试用 Guid 直接 set（测试值，随后恢复）
        try:
            test = unreal.Guid()
            a.set_editor_property('content_bundle_guid', test)
            log('SET Guid() OK')
            a.set_editor_property('content_bundle_guid', g)  # 恢复
            log('restored')
        except Exception as e:
            log('SET Guid err ' + str(e)[:100])
        break
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_guid_api_result.txt", _L)
except Exception:
    pass
