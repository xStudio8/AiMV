# -*- coding: utf-8 -*-
"""探测 UE 5.8 MRQ warm-up / 帧率 / 输出格式 API，避免用错类导致渲染失败。只读。"""
import unreal
MARK = '===ACOM_WU==='
_L = []
def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

# 1) warm-up 相关 setting 类是否存在
for cls_name in ('MoviePipelineWarmUpSetting', 'MoviePipelineAntiAliasingSetting',
                 'MoviePipelineOutputSetting', 'MoviePipelineConsoleVariableSetting'):
    ok = hasattr(unreal, cls_name)
    log('class %s = %s' % (cls_name, ok))

# 2) AntiAliasingSetting 的 warm-up 属性
if hasattr(unreal, 'MoviePipelineAntiAliasingSetting'):
    for prop in ('spatial_sample_count', 'temporal_sample_count', 'render_warm_up_count',
                 'use_camera_cut_warm_up', 'warm_up_frame_count'):
        try:
            unreal.MoviePipelineAntiAliasingSetting.get_editor_property(None, prop)
            log('AA prop %s = EXISTS' % prop)
        except Exception as e:
            msg = str(e)
            log('AA prop %s = %s' % (prop, 'EXISTS' if 'not' not in msg.lower() and 'invalid' not in msg.lower() else 'NO'))

# 3) OutputSetting 帧率属性
if hasattr(unreal, 'MoviePipelineOutputSetting'):
    tmp = unreal.MoviePipelineOutputSetting()
    for prop in ('frame_rate', 'output_frame_rate', 'bput_frame_rate'):
        try:
            tmp.get_editor_property(prop)
            log('OUT prop %s = EXISTS' % prop)
        except Exception as e:
            log('OUT prop %s = NO (%s)' % (prop, str(e)[:40]))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "probe_warmup_api_result.txt", _L)
except Exception:
    pass
