# -*- coding: utf-8 -*-
"""诊断 M_WallVideoPlayer 屏幕材质的视频链路：材质参数 -> MediaTexture -> MediaPlayer。"""
import unreal

MARK = '===ACOM_WV==='
def log(s): print(MARK + ' ' + str(s))

# 1) 找 M_WallVideoPlayer 材质资产
log('--- 1. 材质资产 ---')
mat = None
for path in ('/Game/VirtualSet/Materials/M_WallVideoPlayer',
             '/Game/M_WallVideoPlayer',
             '/Game/VirtualSet/Media/M_WallVideoPlayer'):
    m = unreal.EditorAssetLibrary.load_asset(path)
    if m:
        mat = m
        log('found at ' + path)
        break
if not mat:
    # 全资产库搜
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    ads = ar.get_assets_by_class(unreal.Name('Material'), True)
    for ad in ads:
        if 'WallVideoPlayer' in str(ad.asset_name):
            log('found via registry: ' + str(ad.package_name))
            mat = unreal.EditorAssetLibrary.load_asset(str(ad.package_name))
            break
if mat:
    # 材质表达式：找 TextureSampleParameter2D / MediaTexture 引用
    try:
        exprs = mat.get_editor_property('expressions')
        log('expressions count=' + str(len(exprs)))
        for e in exprs:
            en = e.get_name()
            cls = e.get_class().get_name()
            if any(k in cls for k in ('Texture', 'Parameter', 'Movie')):
                log('  expr %s (%s)' % (en, cls))
                for p in ('parameter_name', 'texture', 'default_value'):
                    try:
                        v = e.get_editor_property(p)
                        log('    .%s=%s' % (p, v.get_name() if hasattr(v, 'get_name') else str(v)[:50]))
                    except Exception:
                        pass
    except Exception as ex:
        log('expressions err ' + str(ex)[:80])
else:
    log('M_WallVideoPlayer NOT FOUND as asset')

# 2) 关卡里 Mod_16x9_monitor 组件材质
log('--- 2. 场景显示器组件 ---')
sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
sub.load_level('/Game/MV/Maps/MV_Stage')
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    lb = a.get_actor_label()
    if 'monitor' in lb.lower() or '16x9' in lb.lower():
        log('actor: ' + lb)
        comps = a.get_components_by_class(unreal.StaticMeshComponent)
        for c in comps:
            try:
                mats = c.get_editor_property('override_materials')
                for i, m in enumerate(mats):
                    if m:
                        log('  slot%d = %s' % (i, m.get_name()))
            except Exception:
                pass

# 3) 所有 MediaPlayer / MediaTexture 资产
log('--- 3. MediaPlayer/MediaTexture 资产 ---')
ar = unreal.AssetRegistryHelpers.get_asset_registry()
for klass, kn in ((unreal.MediaPlayer, 'MediaPlayer'), (unreal.MediaTexture, 'MediaTexture')):
    try:
        ads = ar.get_assets_by_class(unreal.Name(kn), True)
        for ad in ads:
            log('  %s: %s' % (kn, ad.package_name))
    except Exception as e:
        log('  %s err %s' % (kn, str(e)[:60]))
log('DONE')
