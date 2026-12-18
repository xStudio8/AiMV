# -*- coding: utf-8 -*-
"""探测 MediaBundle / ProxyMediaSource 的可写属性，找塞视频的入口。"""
import os
import unreal

# Scripts/MV（本文件在 acom/ 下一层）
_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT_ROOT = os.path.dirname(_MV_ROOT)
_MOVIE = os.path.join(_PROJECT_ROOT, "Content", "Movies", "UDE-Dance.mp4").replace("\\", "/")

MARK = '===ACOM_MW==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

# 1. ProxyMediaSource 属性
proxy = None
mb = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_01')
if mb:
    for prop in ('media_source', 'get_media_source'):
        try:
            obj = mb.get_editor_property(prop) if not prop.startswith('get_') else getattr(mb, prop)()
            if obj:
                proxy = obj
                log('proxy via ' + prop + ' = ' + obj.get_class().get_name())
                break
        except Exception:
            pass

if proxy:
    log('--- ProxyMediaSource 可读属性 ---')
    for p in ('url', 'file_path', 'media_source', 'source', 'proxy_source', 'open_source'):
        try:
            v = proxy.get_editor_property(p)
            log('  ' + p + ' = ' + str(v)[:120])
        except Exception as e:
            pass
    log('--- 所有 reflected props ---')
    try:
        props = [p for p in dir(proxy) if not p.startswith('_')]
        log('  ' + str(props[:60]))
    except Exception:
        pass
    log('--- 尝试写 URL（探测,不保存）---')
    for p in ('url', 'file_path', 'source_url'):
        try:
            proxy.set_editor_property(p, _MOVIE)
            log('  SET OK: ' + p)
            break
        except Exception as e:
            log('  SET FAIL ' + p + ': ' + str(e)[:80])

# 2. MediaBundle 的方法
log('--- MediaBundle methods ---')
try:
    log(str([m for m in dir(mb) if not m.startswith('_')][:50]))
except Exception:
    pass

# 3. FileMediaSource 创建测试（临时,不保存）
log('--- 创建 FileMediaSource 测试 ---')
try:
    at = unreal.AssetToolsHelpers.get_asset_tools()
    fms = at.create_asset('MS_UDE_Test', '/Game/Movies',
                          unreal.FileMediaSource, unreal.FileMediaSourceFactoryNew())
    if fms:
        log('created FileMediaSource OK')
        try:
            fms.set_file_path(_MOVIE)
            log('set_file_path OK: ' + str(fms.get_file_path()))
        except Exception as e:
            log('set_file_path err ' + str(e)[:80])
        # 删除测试资产
        try:
            unreal.EditorAssetLibrary.delete_asset('/Game/Movies/MS_UDE_Test')
            log('deleted test asset')
        except Exception:
            pass
    else:
        log('create returned None')
except Exception as e:
    log('create FileMediaSource err ' + str(e)[:150])

# 4. MediaPlayer open_url 测试
log('--- MediaPlayer open_url 探测 ---')
mp = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_01_InnerAssets/MediaP_VideoBundle_01')
if mp:
    log('MediaPlayer loaded, url=' + str(mp.get_url()))
    try:
        ok = mp.open_url(_MOVIE)
        log('open_url returned ' + str(ok))
    except Exception as e:
        log('open_url err ' + str(e)[:100])
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_media_write_result.txt", _L)
except Exception:
    pass
