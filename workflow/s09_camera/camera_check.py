# -*- coding: utf-8 -*-
"""workflow/s09_camera/camera_check.py — 相机正确性几何校验（014 特性 / 验证矩阵）。

对 camera_lock.json 的每个 shot 计算四个几何量：
  1. FOV        : 水平 FOV + 换算 16:9 垂直 FOV
  2. 距离       : 相机 loc 到角色锚点（胸口高度）的直线距离
  3. 中心连线   : 相机 forward 与 (角色锚点-相机) 的夹角（瞄准偏差）
  4. 视锥覆盖   : 人物角高度 / 垂直 FOV（≤0.8 才算留边合格）

判定阈值（可在 THRESHOLDS 调整）：瞄准偏差 ≤ 10°、人物角高占比 ≤ 0.8。
角色锚点：SPAWN_LOC + 胸口高度（默认 165*0.6 ≈ 99）。

用法: python Scripts/MV/workflow/s09_camera/camera_check.py [song_id]   # 默认读 config/<song_id>
退出码: 全部机位合格 = 0，否则 = 1。
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
PROJECT = os.path.dirname(os.path.dirname(MV))

# ---- 可调参数 ----
CHARACTER_HEIGHT = 165.0        # UE 单位（cm），Fritia 全身高
AIM_HEIGHT_RATIO = 0.6          # 瞄准点取身高 60% 处（胸口）
SPAWN_LOC = (0.0, 0.0, 0.0)     # mv_pipeline.py CONFIG_MMD.SPAWN_LOC
RES_W, RES_H = 1280.0, 720.0    # 当前渲染分辨率（16:9）
THRESHOLDS = {"aim_deg": 10.0, "vfill_max": 0.8}

DEG = math.pi / 180.0


def rotator_forward(pitch_deg, yaw_deg):
    """UE FRotator→forward 向量（X 前、Y 右、Z 上，pitch 抬头为正）。"""
    p, y = pitch_deg * DEG, yaw_deg * DEG
    return (math.cos(p) * math.cos(y),
            math.cos(p) * math.sin(y),
            math.sin(p))


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_len(v):
    return math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def aim_angle_deg(forward, to_target):
    """两向量夹角（度）。任一向量为零向量时返回 None。"""
    lf, lt = v_len(forward), v_len(to_target)
    if lf == 0 or lt == 0:
        return None
    c = max(-1.0, min(1.0, v_dot(forward, to_target) / (lf * lt)))
    return math.acos(c) / DEG


def main():
    song_id = sys.argv[1] if len(sys.argv) > 1 else "rainbow"
    lock_path = os.path.join(MV, "config", song_id, "camera_lock.json")
    lock = json.load(open(lock_path, encoding="utf-8"))
    shots = lock.get("shots") or []
    if not shots:
        print("camera_lock.json 无 shots")
        return 1

    aim_point = (SPAWN_LOC[0], SPAWN_LOC[1],
                 SPAWN_LOC[2] + CHARACTER_HEIGHT * AIM_HEIGHT_RATIO)
    hfov = 0.0
    rows, bad = [], []
    for s in shots:
        cam = s.get("camera", "?")
        loc = s.get("loc") or [0, 0, 0]
        rot = s.get("rot") or [0, 0, 0]
        fov_h = float(s.get("fov", 0))
        distance = v_len(v_sub(tuple(loc), aim_point))
        # 垂直 FOV：tan(vfov/2) = tan(hfov/2) * (H/W)
        vfov = 2 * math.atan(math.tan(fov_h * DEG / 2) * RES_H / RES_W) / DEG
        # 人物角高度 / 垂直 FOV
        angular_h = 2 * math.atan(CHARACTER_HEIGHT / 2 / distance) / DEG \
            if distance else float("inf")
        vfill = angular_h / vfov if vfov else float("inf")
        # 中心连线：forward vs 指向角色胸口
        fwd = rotator_forward(rot[0], rot[1])
        ang = aim_angle_deg(fwd, v_sub(aim_point, tuple(loc)))
        aim_ok = ang is not None and ang <= THRESHOLDS["aim_deg"]
        fill_ok = vfill <= THRESHOLDS["vfill_max"]
        status = "OK" if (aim_ok and fill_ok) else "FAIL"
        rows.append((status, cam, s.get("id", "?"), distance, fov_h,
                     vfov, ang, vfill))
        if status != "OK":
            bad.append("%s/%s" % (cam, s.get("id", "?")))

    print("=" * 72)
    print("相机几何校验  song=%s  锚点=(%.0f,%.0f,%.0f)+胸口%.0fcm  %dx%d"
          % (song_id, aim_point[0], aim_point[1], aim_point[2],
             CHARACTER_HEIGHT * AIM_HEIGHT_RATIO, RES_W, RES_H))
    print("=" * 72)
    for st, cam, shot_id, dist, fh, fv, ang, vfill in rows:
        a = "%.1f°" % ang if ang is not None else "N/A"
        print("[%s] %-10s %-12s 距离=%.0f  hFOV=%.1f°  vFOV=%.1f°  "
              "瞄准偏差=%s  视锥占比=%.2f" % (st, cam, shot_id, dist, fh, fv,
                                             a, vfill))
    print("=" * 72)
    print("TOTAL=%s" % ("PASS" if not bad else "FAIL " + ",".join(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
