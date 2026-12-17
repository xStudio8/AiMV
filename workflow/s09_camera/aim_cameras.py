# -*- coding: utf-8 -*-
"""workflow/s09_camera/aim_cameras.py — 相机自动瞄准校正。

对 camera_lock.json 的每个 shot：
  1. 位置不动，旋转改为精确瞄准角色锚点（胸口高度）——消除瞄准偏差；
  2. 视锥占比 > VFILL_MAX 的机位沿视线方向拉远，直至占比 ≤ VFILL_MAX；
  3. 回写 camera_lock.json（dirty=true），随后用 apply_camera_lock.py 落到关卡。

用法: python Scripts/MV/workflow/s09_camera/aim_cameras.py [song_id]
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))

DEG = math.pi / 180.0
CHARACTER_HEIGHT = 165.0
AIM_HEIGHT_RATIO = 0.6
SPAWN_LOC = (0.0, 0.0, 0.0)
VFILL_MAX = 0.75


def anchor():
    return tuple(SPAWN_LOC[i] + (CHARACTER_HEIGHT * AIM_HEIGHT_RATIO if i == 2 else 0.0)
                 for i in range(3))


def main():
    song_id = sys.argv[1] if len(sys.argv) > 1 else "rainbow"
    lock_path = os.path.join(MV, "config", song_id, "camera_lock.json")
    with open(lock_path, encoding="utf-8") as f:
        lock = json.load(f)

    a = anchor()
    print("锚点: (%.0f, %.0f, %.0f)" % a)
    for shot in lock.get("shots") or []:
        loc = shot.get("loc") or [0.0, -450.0, 170.0]
        dx, dy, dz = a[0] - loc[0], a[1] - loc[1], a[2] - loc[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        yaw = math.atan2(dy, dx) / DEG
        pitch = math.atan2(dz, math.sqrt(dx * dx + dy * dy)) / DEG

        # 视锥占比近似：人物全高张角 / vFOV；> VFILL_MAX 则按比例拉远
        fov = float(shot.get("fov") or 52.7)
        vfov_h = 2 * math.atan(math.tan(fov * DEG / 2) * RES_H / RES_W) / DEG
        vfill = (2 * math.atan((CHARACTER_HEIGHT / 2) / dist) / DEG) / vfov_h if dist else 9.9
        note = ""
        if vfill > VFILL_MAX:
            dist_new = dist * vfill / VFILL_MAX
            unit = (dx / dist, dy / dist, dz / dist)
            loc = [a[i] - unit[i] * dist_new for i in range(3)]
            note = " 拉远 %.0f->%.0f" % (dist, dist_new)
        shot["loc"] = [round(v, 1) for v in loc]
        shot["rot"] = [round(pitch, 1), round(yaw, 1), 0.0]
        print("%-14s %-8s dist=%.0f vfill=%.2f -> 瞄准(%.1f, %.1f)%s"
              % (shot.get("camera"), shot.get("id"), dist, min(vfill, 9.9), pitch, yaw, note))

    lock["dirty"] = True
    with open(lock_path, "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False, indent=2)
    print("已回写 %s（dirty=true，待 apply_camera_lock 落关卡）" % lock_path)
    return 0


RES_W, RES_H = 1280.0, 720.0

if __name__ == "__main__":
    sys.exit(main())
