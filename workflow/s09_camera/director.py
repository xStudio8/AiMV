# -*- coding: utf-8 -*-
"""导演类（MVDirector）——MV 镜头管理唯一入口。

职责（014 特性：镜头由管线代码管理，禁止手工逐台调参死磕）：
  1. plan    段落表(sections.json) → 镜头清单（机位角色、起止帧）
  2. compose 每台机位的 transform：位置尊重既有 artistic 摆位，
             旋转自动瞄准角色锚点，视锥占比超限自动拉远
  3. verify  几何校验：瞄准偏差 ≤ AIM_MAX、人物视锥占比 ≤ VFILL_MAX
  4. emit    回写 config/<song>/camera_lock.json（单一事实源；
             apply_camera_lock.py 负责落关卡，write_camera_cuts 负责写切镜）

命令行:
  python Scripts/MV/workflow/s09_camera/director.py plan   [song_id]
  python Scripts/MV/workflow/s09_camera/director.py verify [song_id]
退出码: verify 全绿=0 否则=1。
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))

# ---- 可调参数（全片统一口径） ----
CHARACTER_HEIGHT = 165.0        # 角色全高（UE cm）
AIM_HEIGHT_RATIO = 0.6          # 瞄准点取身高 60%（胸口）
SPAWN_LOC = (0.0, 0.0, 0.0)     # 角色锚点水平位置
RES_W, RES_H = 1280.0, 720.0    # 渲染分辨率（16:9）
AIM_MAX = 10.0                  # 瞄准偏差上限（度）
VFILL_MAX = 0.75                # 人物视锥占比上限
DEG = math.pi / 180.0


def _anchor():
    z = SPAWN_LOC[2] + CHARACTER_HEIGHT * AIM_HEIGHT_RATIO
    return (SPAWN_LOC[0], SPAWN_LOC[1], z)


def _forward(pitch_deg, yaw_deg):
    """UE FRotator→单位 forward（X 前 Y 右 Z 上，pitch 抬头为正）。"""
    p, y = pitch_deg * DEG, yaw_deg * DEG
    return (math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p))


def _aim_rot(loc, target):
    """位置→精确瞄准 target 的 UE Rotator (pitch, yaw, roll=0)。"""
    dx, dy, dz = target[0] - loc[0], target[1] - loc[1], target[2] - loc[2]
    pitch = math.atan2(dz, math.hypot(dx, dy)) / DEG
    yaw = math.atan2(dy, dx) / DEG
    return (round(pitch, 1), round(yaw, 1), 0.0)


def _vfill(loc, fov_h):
    """人物全高张角 / 垂直 FOV（loc 距离越近占比越大）。"""
    a = _anchor()
    dist = math.dist(loc, a)
    if dist <= 0:
        return 9.9
    vfov_h = 2 * math.atan(math.tan(fov_h * DEG / 2) * RES_H / RES_W) / DEG
    return (2 * math.atan((CHARACTER_HEIGHT / 2) / dist) / DEG) / vfov_h


class MVDirector:
    """镜头管理导演类：plan → compose → verify → emit。"""

    def __init__(self, song_id):
        self.song_id = song_id
        cfg_dir = os.path.join(MV, "config", song_id)
        with open(os.path.join(cfg_dir, "sections.json"), encoding="utf-8") as f:
            self.sections = json.load(f)["sections"]
        self.lock_path = os.path.join(cfg_dir, "camera_lock.json")
        with open(self.lock_path, encoding="utf-8") as f:
            self.lock = json.load(f)
        self.anchor = _anchor()

    # ---- 1. plan：段落表 → 镜头清单（机位角色沿用 sections.cam） ----
    def plan(self):
        by_id = {s.get("id"): s for s in self.lock.get("shots") or []}
        shots = []
        for sec in self.sections:
            prev = by_id.get(sec["id"], {})
            shots.append({
                "id": sec["id"],
                "camera": sec["cam"],
                "loc": prev.get("loc") or list(SPAWN_LOC)[:2] + [170.0],
                "rot": prev.get("rot") or [0.0, 0.0, 0.0],
                "fov": prev.get("fov") or 52.7,
                "sec": sec["start"],
            })
        return shots

    # ---- 2. compose：瞄准 + 构图约束（位置不动，超限拉远） ----
    def compose(self, shots):
        a = self.anchor
        for s in shots:
            loc = list(s["loc"])
            s["rot"] = list(_aim_rot(loc, a))
            vfill = _vfill(loc, s["fov"])
            if vfill > VFILL_MAX:
                dx, dy, dz = a[0] - loc[0], a[1] - loc[1], a[2] - loc[2]
                dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                k = vfill / VFILL_MAX
                s["loc"] = [round(a[i] - (a[i] - loc[i]) * k, 1) for i in range(3)]
                s["rot"] = list(_aim_rot(s["loc"], a))
        return shots

    # ---- 3. verify：几何校验（与 014 验证矩阵同口径） ----
    def verify(self, shots=None):
        shots = shots if shots is not None else self.lock.get("shots") or []
        report, ok_all = [], True
        for s in shots:
            loc, rot = s["loc"], s["rot"]
            fov_h = float(s.get("fov") or 52.7)
            fw = _forward(rot[0], rot[1])
            a = self.anchor
            to = (a[0] - loc[0], a[1] - loc[1], a[2] - loc[2])
            dist = math.sqrt(sum(v * v for v in to))
            dot = sum(fw[i] * to[i] for i in range(3))
            aim = math.acos(max(-1.0, min(1.0, dot / (math.sqrt(sum(v*v for v in fw)) * dist or 1e-9)))) / DEG if dist else 9.9
            vfill = _vfill(loc, fov_h)
            ok = aim <= AIM_MAX and vfill <= VFILL_MAX
            ok_all = ok_all and ok
            report.append({"camera": s["camera"], "id": s["id"], "dist": dist,
                           "aim": aim, "vfill": vfill, "ok": ok})
        return report, ok_all

    # ---- 4. emit：写回 camera_lock.json ----
    def emit(self, shots):
        self.lock["shots"] = shots
        self.lock["dirty"] = True
        with open(self.lock_path, "w", encoding="utf-8") as f:
            json.dump(self.lock, f, ensure_ascii=False, indent=2)
        return self.lock_path


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "verify"
    song_id = argv[2] if len(argv) > 2 else "rainbow"
    d = MVDirector(song_id)
    if cmd == "plan":
        shots = d.compose(d.plan())
        d.emit(shots)
        print("[Director] plan 已生成并回写 %s" % d.lock_path)
        return 0
    if cmd == "verify":
        report, ok_all = d.verify()
        for r in report:
            print("[%s] %-14s %-8s dist=%.0f aim=%.1f° vfill=%.2f"
                  % ("OK" if r["ok"] else "FAIL", r["camera"], r["id"],
                     r["dist"], r["aim"], r["vfill"]))
        print("[Director] VERDICT=%s" % ("PASS" if ok_all else "FAIL"))
        return 0 if ok_all else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
