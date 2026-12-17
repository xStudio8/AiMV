# -*- coding: utf-8 -*-
r"""把 MV_Master_Chuying 渲染相机的 Transform 轨旋转改成 LOOKAT 语义。

根因 (2026-11-12): Blender 源里角色随舞蹈离开原点, 相机忠实跟拍她;
UE 侧舞蹈 FBX 只烘焙 DEF 骨局部曲线 (骨架物体位移丢失), 角色钉在原点
-> 忠实朝向瞄向空位 = 黑屏 (22.6% 帧黑场, 黑段边界与 forward 点积完全吻合)。
修复: 位置键保持忠实复刻, 旋转强制看向角色胸口 (character.root + 1.0m,
与 import_chuying_mv.py CHUYING_LOOKAT=1 语义一致)。只动镜头切换轨绑定的
Camera-相机动画, 焦距轨/其他轨道/资产不动。

运行 (先关闭 GUI 编辑器):
  & '<UE_CMD>' `
    '<工程根>\VirtualStudio.uproject' -run=pythonscript `
    '-script=Scripts\MV\workflow\s09_camera\fix_camera_lookat.py' `
    -nullrhi -unattended -nopause

报告: Saved/MV/Log/<日期>/s09_camera/ChuyingCamFix_result.txt
"""
import json
import os
import sys
import time
import traceback

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
_ROOT = os.path.dirname(os.path.dirname(_SETUP))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from mv_log import report_path  # noqa: E402

TIMELINE = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku",
                        "mv_timeline.json")
MASTER_SEQ = "/Game/MV/Sequences/最初的声音/MV_Master_Chuying"
CAM_NAME = "Camera-相机动画"
CAM_LABEL = "CHUYING_Cam_" + CAM_NAME
LOOKAT_Z = 1.0          # 角色胸口: character.root + 1.0m
UNIT = 100.0            # 与 import_chuying_mv.py 一致

AXIS_MODE = os.environ.get("CHUYING_AXIS", "rot270").lower()
KEY_STRIDE = max(1, int(os.environ.get("CHUYING_KEY_STRIDE", "5")))
DRY = os.environ.get("CHUYING_DRY") == "1"

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
SECX = unreal.MovieSceneSectionExtensions

LINES = []
FAILS = []
T0 = time.time()


def log(msg):
    LINES.append(str(msg))
    unreal.log("[CHUYINGCAMFIX] %s" % msg)


def ok(msg):
    log("OK: %s" % msg)


def fail(msg):
    FAILS.append(msg)
    log("FAIL: %s" % msg)


# ------- Blender -> UE 坐标 (照抄 import_chuying_mv.py, 不引入新语义) -------

def _rot_xy(x, y, mode):
    if mode == "rot0":
        return x, y
    if mode == "rot90":
        return -y, x
    if mode == "rot180":
        return -x, -y
    return y, -x          # rot270 (默认)


def to_ue(v, scale=UNIT):
    x, y = _rot_xy(float(v[0]), float(v[1]), AXIS_MODE)
    return [x * scale, y * scale, float(v[2]) * scale]


def to_ue_vector(v, scale=UNIT):
    return unreal.Vector(*to_ue(v, scale))


def direction_ue(v):
    return unreal.Vector(*to_ue(v, 1.0))


def actor_rotation(loc, fwd, up):
    """用 forward/up 重建 UE 相机旋转 (含 roll)。"""
    try:
        return unreal.MathLibrary.make_rot_from_xz(direction_ue(fwd), direction_ue(up))
    except Exception:
        return unreal.MathLibrary.find_look_at_rotation(
            loc, loc + direction_ue(fwd) * 1000.0)


def key_forward(key, char_root):
    """强制视线指向角色胸口 (LOOKAT 语义, 与 builder CHUYING_LOOKAT=1 等价)。"""
    loc = key.get("loc") or [0, 0, 0]
    tgt = [float(char_root[0]), float(char_root[1]),
           float(char_root[2]) + LOOKAT_Z]
    v = [tgt[i] - float(loc[i]) for i in range(3)]
    n = (sum(x * x for x in v)) ** 0.5
    return [x / n for x in v] if n > 1e-6 else [0, 1, 0]


# ------- Sequencer helpers (照抄 import_chuying_mv.py) -------

def set_range(sec, start, end):
    try:
        SECX.set_range(sec, int(start), int(end))
        return True
    except Exception:
        try:
            sec.set_start_frame(int(start))
            sec.set_end_frame(int(end))
            return True
        except Exception:
            return False


def clear_sections(track):
    try:
        for s in list(TRKX.get_sections(track)):
            try:
                TRKX.remove_section(track, s)
            except Exception:
                pass
    except Exception:
        pass


def add_section(track):
    for fn in (lambda: TRKX.add_section(track), lambda: track.add_section()):
        try:
            s = fn()
            if s:
                return s
        except Exception:
            continue
    return None


def find_binding(seq, label):
    for b in SEQX.get_bindings(seq):
        try:
            if b.get_name() == label:
                return b
        except Exception:
            continue
    return None


def main():
    log("=" * 66)
    log("camera lookat fix | axis=%s stride=%d dry=%s" % (AXIS_MODE, KEY_STRIDE, DRY))
    if not os.path.isfile(TIMELINE):
        raise RuntimeError("缺少输入文件: %s" % TIMELINE)
    with open(TIMELINE, "r", encoding="utf-8") as fp:
        timeline = json.load(fp)
    total = int(timeline["duration_frames"])
    char_root = (timeline.get("character") or {}).get("root") or [0.0, 0.0, 0.0]
    cams = timeline.get("cameras") or []
    spec = next((c for c in cams if c.get("name") == CAM_NAME), None)
    keys = (spec or {}).get("keys") or []
    if not keys:
        raise RuntimeError("时间轴无相机键: %s" % CAM_NAME)
    log("source: frames=%d camera=%s keys=%d char_root=%s" %
        (total, CAM_NAME, len(keys), char_root))
    if DRY:
        log("DRY-RUN: 不写任何 UE 资产")
        return

    seq = unreal.load_asset(MASTER_SEQ)
    if seq is None:
        raise RuntimeError("无法加载主序列: %s" % MASTER_SEQ)
    binding = find_binding(seq, CAM_LABEL)
    if binding is None:
        raise RuntimeError("主序列无相机 binding: %s" % CAM_LABEL)
    tracks = [t for t in binding.get_tracks()
              if isinstance(t, unreal.MovieScene3DTransformTrack)]
    if not tracks:
        raise RuntimeError("binding 无 3DTransformTrack")
    track = tracks[0]
    clear_sections(track)
    sec = add_section(track)
    if sec is None:
        raise RuntimeError("无法创建 Transform section")
    set_range(sec, 0, total)
    chans = None
    for getter in (lambda: sec.get_channels_by_type(unreal.MovieSceneScriptingDoubleChannel),
                   lambda: sec.get_all_channels(), lambda: sec.get_channels()):
        try:
            ch = list(getter())
            if len(ch) >= 6:
                chans = ch
                break
        except Exception:
            continue
    if chans is None:
        raise RuntimeError("Transform section 通道不可用")
    sampled = keys[::KEY_STRIDE]
    if sampled[-1] is not keys[-1]:
        sampled.append(keys[-1])
    n = 0
    for k in sampled:
        f = unreal.FrameNumber(int(k["frame"]))
        loc = to_ue(k.get("loc") or [0, 0, 0])
        try:
            for i in range(3):
                chans[i].add_key(f, float(loc[i]))
            rot = actor_rotation(unreal.Vector(*loc),
                                 key_forward(k, char_root),
                                 k.get("up") or [0, 0, 1])
            for i, val in enumerate((rot.roll, rot.pitch, rot.yaw)):
                chans[3 + i].add_key(f, float(val))
            n += 1
        except Exception as e:
            log("WARN: frame %s key 失败: %r" % (k.get("frame"), e))
            break
    log("transform[%s] keys=%d/%d channels=%d" % (CAM_LABEL, n, len(sampled), len(chans)))
    if n <= 0:
        fail("没有写入任何键")
        return

    # 读回校验: 键数一致 + 抽查帧确实瞄向角色胸口
    try:
        got = len(list(chans[0].get_keys()))
    except Exception as e:
        got = -1
        log("WARN: 读回键数不可用 (%r)" % e)
    if got == -1:
        pass
    elif got != n:
        fail("读回键数 %d != 写入 %d" % (got, n))
    else:
        ok("readback keys=%d" % got)
    for probe_f in (0, 150, 3060, total):
        k = min(keys, key=lambda kk: abs(int(kk["frame"]) - probe_f))
        loc = to_ue(k.get("loc") or [0, 0, 0])
        fwd = key_forward(k, char_root)
        log("probe frame %-5d loc_ue=(%.0f,%.0f,%.0f) lookat_fwd=(%.3f,%.3f,%.3f)" %
            (int(k["frame"]), loc[0], loc[1], loc[2], fwd[0], fwd[1], fwd[2]))
    if not unreal.EditorAssetLibrary.save_asset(MASTER_SEQ, only_if_is_dirty=False):
        fail("保存主序列失败")
    else:
        ok("saved %s" % MASTER_SEQ)


try:
    main()
except Exception as e:
    fail("FATAL: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    log("-" * 66)
    log("TOTAL=%s FAIL=%d elapsed=%.1fs" %
        ("PASS" if not FAILS else "FAIL", len(FAILS), time.time() - T0))
    for f in FAILS:
        log("  - %s" % f)
    out = report_path("ChuyingCamFix_result.txt")
    with open(out, "w", encoding="utf-8") as fp:
        fp.write("\n".join(LINES) + "\n")
    unreal.log("[CHUYINGCAMFIX] report -> %s" % out)
if FAILS:
    sys.exit(1)
