# -*- coding: utf-8 -*-
"""探测 MediaBundle 资产内部结构，确认如何把 UDE-Dance.mp4 塞进去。"""
import unreal

MARK = '===ACOM_MB==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

# 1. MediaBundle 资产属性
mb = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Media/VideoBundle_01')
if mb:
    log('Asset: VideoBundle_01 class=' + mb.get_class().get_name())
    # 列出所有可读属性
    for prop in ('media_player', 'media_texture', 'media_source', 'url', 'source',
                 'player', 'texture', 'material', 'material_instance', 'auto_play'):
        try:
            v = mb.get_editor_property(prop)
            log('  ' + prop + ' = ' + str(v))
        except Exception:
            pass
    # 反射所有属性名（含 media 关键字）
    try:
        allprops = [p for p in dir(mb) if 'media' in p.lower() or 'source' in p.lower() or 'url' in p.lower()]
        log('  reflected props: ' + str(allprops))
    except Exception:
        pass
else:
    log('VideoBundle_01 not found')

# 2. 系内资产：MediaP_VideoBundle_01 / T_VideoBundle_01_BC / MI_VideoBundle_01
for p in ('/Game/VirtualSet/Media/VideoBundle_01_InnerAssets/MediaP_VideoBundle_01',
          '/Game/VirtualSet/Media/VideoBundle_01_InnerAssets/T_VideoBundle_01_BC',
          '/Game/VirtualSet/Media/VideoBundle_01_InnerAssets/MI_VideoBundle_01',
          '/Game/VirtualSet/Media/VideoBundle_01_InnerAssets/RT_VideoBundle_01_LensDisplacement'):
    o = unreal.EditorAssetLibrary.load_asset(p)
    if o:
        cls = o.get_class().get_name()
        line = p.split('/')[-1] + ' :: ' + cls
        if isinstance(o, unreal.MediaPlayer):
            try: line += ' url=' + str(o.get_url())
            except Exception: pass
        if isinstance(o, unreal.MediaTexture):
            try: line += ' player=' + str(o.get_editor_property('media_player'))
            except Exception: pass
        log(line)

# 3. VideoBundle_01 是不是 MediaBundle 类
log('--- MediaBundle class info ---')
try:
    log('MediaBundle class = ' + str(unreal.MediaBundle))
except Exception as e:
    log('no MediaBundle class: ' + str(e))

# 4. 尝试创建 FileMediaSource 指向 UDE-Dance.mp4（不保存，只探测）
log('--- FileMediaSource test ---')
try:
    fms = unreal.EditorAssetLibrary.load_asset('/Game/Movies/MS_UDE_Dance')
    if fms:
        log('MS_UDE_Dance exists, path=' + str(fms.get_editor_property('file_path')))
    else:
        log('MS_UDE_Dance not created yet')
except Exception as e:
    log('fms err ' + str(e))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_mediabundle_result.txt", _L)
except Exception:
    pass
