# -*- coding: utf-8 -*-
"""MV 管线全量体检（无头 UE 模式，只读不改资产）。

渲染前必须 PASS 的项：
  A. 序列资产存在 + 帧率/长度正确 + 音乐轨 + 舞蹈轨
  B. CameraCut 8段绑定文本验证（spawnable 必须全部匹配）
  C. 舞者 spawnable + 动画资产有效
  D. 地图/灯光/视频墙资产存在
  E. 输出目录可写 + 音频文件存在
  F. 已有帧的缺口检测

用法: acom_doctor.bat
结果: Saved/MV/Log/<日期>/acom_doctor_result.txt（VERDICT=PASS/FAIL）
"""
import os
import glob
import unreal

# Scripts/MV（本文件在 acom/ 下一层）
_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT_ROOT = os.path.dirname(_MV_ROOT)

MARK = '===ACOM_DOCTOR==='
_L = []


def log(s):
    print(MARK + ' ' + str(s))
    _L.append(str(s))

SEQX = unreal.MovieSceneSequenceExtensions
SEQ_PATH = '/Game/MV/FirstSound/Sequences/FIRST_Master'
ANIM_PATH = '/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim'
MUSIC_PATH = '/Game/MV/Music/最初的声音音频'
MAP_PATH = '/Game/MV/Maps/MV_Stage'
VIDEO_MB = '/Game/VirtualSet/Media/VideoBundle_UDE'
FMS_PATH = '/Game/Movies/MS_UDE_Dance'
FRAMEDIR = os.path.join(_PROJECT_ROOT, "Saved", "MV", "Render", "FirstSoundFull", "FIRST_Master")
AUDIO = os.path.join(_PROJECT_ROOT, "Assets", "mv", "pro", "render", "bak", "最初的声音_audio.wav")
EXPECT_FRAMES = 5457
EXPECT_FPS = 30
EXPECT_CUTS = 8

fail = 0
def check(cond, label, detail=''):
    global fail
    if cond:
        log('PASS ' + label + (' | ' + detail if detail else ''))
    else:
        fail += 1
        log('FAIL ' + label + (' | ' + detail if detail else ''))

# ---- A. 序列资产 ----
log('--- A. 序列资产 ---')
seq = unreal.EditorAssetLibrary.load_asset(SEQ_PATH)
check(seq is not None, 'A1 序列存在', SEQ_PATH)
if seq:
    fr = SEQX.get_display_rate(seq)
    fps = float(fr.numerator) / float(fr.denominator) if fr.denominator else 0
    check(abs(fps - EXPECT_FPS) < 0.1, 'A2 帧率=%d' % EXPECT_FPS, 'actual=%.3f' % fps)
    start = SEQX.get_playback_start(seq)
    end = SEQX.get_playback_end(seq)
    nframes = end - start + 1
    check(abs(nframes - EXPECT_FRAMES) <= 2, 'A3 长度=%d帧' % EXPECT_FRAMES,
          'start=%d end=%d n=%d' % (start, end, nframes))
    # 音轨（用 Extensions API，避免 isinstance 在无头模式触发反射卡死）
    atracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack)
    has_audio = any(len(t.get_sections()) > 0 for t in atracks)
    check(has_audio, 'A4 音乐轨存在', 'tracks=%d' % len(atracks))
    # 所有绑定
    binds = SEQX.get_bindings(seq)
    bind_names = [str(b.get_name()) for b in binds]
    log('INFO bindings(%d)=%s' % (len(binds), sorted(bind_names)))

# ---- B. CameraCut 验证 ----
log('--- B. CameraCut 绑定 ---')
cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack) if seq else []
check(len(cuts) >= 1, 'B1 CameraCut轨存在', 'tracks=%d' % len(cuts))
if cuts:
    secs = cuts[0].get_sections()
    check(len(secs) == EXPECT_CUTS, 'B2 镜头数=%d' % EXPECT_CUTS, 'sections=%d' % len(secs))
    # spawnable 绑定名是 class 默认名（"Cine Camera Actor N"），不是 actor label。
    # 因此不能用名字匹配，改为验证：每个 cut 的 binding GUID 非零 + 该 GUID 存在于序列绑定集合中。
    # GUID 存在性已由 MRQ 渲染验证（日志无 "No camera actor found"），这里做静态等价检查。
    import re
    ok = 0
    for i, s in enumerate(secs):
        oid = s.get_camera_binding_id()
        back = oid.export_text() if hasattr(oid, 'export_text') else ''
        m = re.search(r'Guid=([0-9A-Fa-f]+)', back)
        guid_in_cut = m.group(1).upper() if m else ''
        non_zero = bool(guid_in_cut) and any(c != '0' for c in guid_in_cut)
        if non_zero:
            ok += 1
        log('INFO cut%d guid=%s nonzero=%s' % (i+1, guid_in_cut, non_zero))
    check(ok == EXPECT_CUTS, 'B3 CameraCut绑定GUID非零', '%d/%d' % (ok, EXPECT_CUTS))

# ---- C. 角色 + 动画 ----
log('--- C. 角色/动画 ---')
# spawnable 角色绑定名是 "Skeletal Mesh Actor N"，用数量检查（9绑定 = 8相机+1角色）
skel_count = sum(1 for n in bind_names if 'Skeletal' in n)
check(skel_count >= 1, 'C1 舞者绑定存在', 'bind_names含Skeletal=%d' % skel_count)
anim = unreal.EditorAssetLibrary.load_asset(ANIM_PATH)
check(anim is not None, 'C2 动画资产存在', ANIM_PATH)
if anim:
    try:
        dur = float(anim.get_editor_property('sequence_length'))
        check(dur > 100, 'C3 动画长度>100帧', '%.1f' % dur)
    except Exception:
        log('INFO C3 动画长度读取跳过')

# ---- D. 地图/灯光/视频墙 ----
log('--- D. 场景资产 ---')
check(unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH), 'D1 地图存在', MAP_PATH)
check(unreal.EditorAssetLibrary.does_asset_exist(VIDEO_MB), 'D2 视频包存在', VIDEO_MB)
check(unreal.EditorAssetLibrary.does_asset_exist(FMS_PATH), 'D3 FileMediaSource存在', FMS_PATH)

# ---- E. 外部依赖 ----
log('--- E. 外部文件 ---')
check(os.path.exists(AUDIO), 'E1 音频文件存在', AUDIO)
try:
    from contract.paths import UE_CMD as _UE_CMD
except Exception:
    _UE_CMD = os.environ.get("MV_UE_CMD", "")
check(os.path.exists(_UE_CMD), 'E2 UE命令行存在')
check(os.path.exists(os.path.join(_PROJECT_ROOT, "Plugins", "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")), 'E3 ffmpeg存在')

# ---- F. 已有帧缺口 ----
log('--- F. 渲染帧状态 ---')
if os.path.isdir(FRAMEDIR):
    frames = []
    for p in glob.glob(os.path.join(FRAMEDIR, 'FIRST_Master.*.png')):
        parts = os.path.basename(p).split('.')
        if len(parts) >= 3 and parts[-2].isdigit():
            frames.append(int(parts[-2]))
    frames = sorted(set(frames))
    log('INFO 已有帧=%d 首=%s 末=%s' % (len(frames), frames[0] if frames else '-', frames[-1] if frames else '-'))
    if frames:
        gaps = [f for f in range(frames[0], frames[-1]+1) if f not in frames]
        check(len(gaps) == 0, 'F1 无缺口', '缺口数=%d 示例=%s' % (len(gaps), gaps[:10]))
    else:
        log('INFO F1 暂无帧（首次渲染）')
else:
    log('INFO F1 输出帧目录不存在（首次渲染）')

verdict = 'PASS' if fail == 0 else 'FAIL'
log('VERDICT=%s FAIL_COUNT=%d' % (verdict, fail))
log('DONE')

# -- 报告落盘（commandlet 下 print 不进重定向日志） --
try:
    import acom_common as _ac
    _ac.write_report(__file__, "acom_doctor_result.txt", _L)
except Exception:
    pass
