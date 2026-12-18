# -*- coding: utf-8 -*-
"""探测 UE Media 框架的准确 API：MediaSource/MediaPlayer 创建与 URL 设置。"""
import unreal

MARK = '===ACOM_MEDIA==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

# 1. 现有 MediaSource 资产类型与 URL 字段
log('--- 现有 MediaSource 资产 ---')
aps = unreal.EditorAssetLibrary.list_assets('/Game', recursive=True)
for ap in aps:
    if 'Media' in ap and not any(x in ap for x in ('Material','Texture','Widget','RenderTarget')):
        obj = unreal.EditorAssetLibrary.load_asset(ap)
        if obj:
            cls = obj.get_class().get_name()
            if 'Media' in cls:
                info = cls
                for prop in ('url', 'file_path', 'file_url'):
                    try:
                        info += ' ' + prop + '=' + str(obj.get_editor_property(prop))
                    except Exception:
                        pass
                log(ap.split('/')[-1] + ' :: ' + info)

# 2. MediaPlayer 可用属性
log('--- MediaPlayer 类属性 ---')
try:
    mp = unreal.MediaPlayer()
    props = [p for p in dir(mp) if not p.startswith('_')]
    log('MediaPlayer methods: ' + str([p for p in props if 'url' in p.lower() or 'play' in p.lower() or 'source' in p.lower()][:20]))
except Exception as e:
    log('MediaPlayer ctor err ' + str(e))

# 3. FileMediaSource 创建测试
log('--- FileMediaSource 探测 ---')
try:
    fms = unreal.FileMediaSource
    log('FileMediaSource class OK')
    # 列出可创建
    log('methods: ' + str([m for m in dir(fms) if 'file' in m.lower() or 'url' in m.lower()][:15]))
except Exception as e:
    log('FileMediaSource err ' + str(e))

# 4. VirtualSetMediaInput BP 属性
log('--- VirtualSetMediaInput BP ---')
bp = unreal.EditorAssetLibrary.load_asset('/Game/VirtualSet/Blueprints/VirtualSetMediaInput')
if bp:
    try:
        gc = bp.generated_class()
        log('generated_class=' + str(gc))
    except Exception as e:
        log('gc err ' + str(e))
else:
    log('BP not found at expected path')
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_media_api_result.txt", _L)
except Exception:
    pass
