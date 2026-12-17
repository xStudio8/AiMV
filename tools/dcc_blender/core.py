# -*- coding: utf-8 -*-
r"""MV DCC 根内核（现位于 dcc_blender/core.py）。

模块功能：提供 Blender 侧各阶段共享的 DCC 内核原语（分段子进程、link 加载、求值帧映射、灯光色板与备份）。
阶段映射（规范第六部分）：全部 dcc_* 模块共享。
坑位全套（已实证）：subprocess 段隔离防 OOM；load(link=True) 只导数据
须手动挂场景；make_local 后蒙皮需重绑本地 rig；渲染求值帧映射
frame_set((f-f0)%alen+1) 绕开 NLA 序列化丢失；Action 分层 API
（layers[].strips[].channelbags[].fcurves）；EEVEE 大场景崩溃用
CYCLES/Workbench；backup .bak<tag> 幂等。

各阶段模块（workflow/sNN/dcc_*.py）经根目录 mv_dcc_core.py shim
`import mv_dcc_core`（shim 再转 dcc_blender.core）。
"""
import json
import os
import subprocess

# 数据工作树根（历史布局 D:\Assets\mv）；换机/迁移只需设 MV_DCC_ROOT 或 MV_PROJECT_DATA_ROOT
_DATA_ROOT = os.environ.get(
    "MV_DCC_ROOT",
    os.path.join(os.environ.get("MV_PROJECT_DATA_ROOT", "D:" + os.sep),
                 "Assets", "mv"))
BD = os.path.join(_DATA_ROOT, "pro", "shots", "shots_breakdown.json")
SHOTS = os.path.join(_DATA_ROOT, "pro", "shots")
CHAR1 = os.path.join(_DATA_ROOT, "workflow", "02_Rig", "CH_SK_Natasha_complete.blend")
CHAR2 = os.path.join(_DATA_ROOT, "workflow", "02_Rig", "MV_02_Rig_CH_SourMiku.blend")
ENV_DIR = os.path.join(_DATA_ROOT, "pro", "lib", "env")
ANIM_DIR = os.path.join(_DATA_ROOT, "addons", "RealMotionPro",
                        "AnimationGen", "AutoRigAnimations")
try:
    _MV_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    import sys as _sys
    if _MV_ROOT not in _sys.path:
        _sys.path.insert(0, _MV_ROOT)
    from contract.paths import BLENDER_CMD as _BLENDER_CMD
except Exception:
    _BLENDER_CMD = os.environ.get("MV_BLENDER", "")
BLENDER = os.environ.get("MV_BLENDER_EXE") or _BLENDER_CMD
FPS = 30
CTRL_PREFIX = ("cs_", "WGT-")

# 灯光五档色板（结构表 lighting 关键词 → (Key 颜色, 能量倍率)）
LIGHT_PALETTE = [
    (("暖光",), (1.0, 0.9, 0.75), 1.0),
    (("冷调", "局部光"), (0.75, 0.85, 1.0), 1.0),
    (("单色", "极简"), (0.9, 0.9, 0.9), 0.55),
    (("全彩", "频闪"), (1.0, 0.85, 0.7), 1.6),
    (("色温升高",), (1.0, 0.95, 0.85), 1.1),
    (("暗蓝",), (0.7, 0.8, 1.0), 0.9),
]
DEFAULT_COL = (0.7, 0.8, 1.0)

# 能量 → 动作映射（结构表驱动）
ENERGY_ACTION = [(0, "Baseball Idle"), (4, "Chicken Dance"),
                 (6, "Jumping Jacks"), (8, "Chicken Dance")]


def log(tag, m):
    print("[%s] %s" % (tag, m), flush=True)


def load_plan(path=BD):
    return json.load(open(path, encoding="utf-8"))


def pick_action(energy):
    act = ENERGY_ACTION[0][1]
    for th, a in ENERGY_ACTION:
        if energy >= th:
            act = a
    return act


def light_palette(lighting, energy):
    for keys, col, mult in LIGHT_PALETTE:
        if any(k in lighting for k in keys):
            return col, mult * (1.5 if energy >= 8 else 1.0)
    return DEFAULT_COL, 1.5 if energy >= 8 else 1.0


def backup_bak(fp, suffix):
    bak = fp + ".bak_" + suffix
    if not os.path.exists(bak):
        shutil_copy(fp, bak)
    return bak


def shutil_copy(src, dst):
    import shutil
    shutil.copy2(src, dst)


def load_linked(path, prefixes=None):
    """Link 模式导对象（手动挂场景——load(link=True) 只导数据）。"""
    import bpy
    with bpy.data.libraries.load(path, link=True) as (df, dt):
        dt.objects = [o for o in df.objects
                      if (prefixes is None
                          or any(o.startswith(p) for p in prefixes))
                      and not o.startswith(CTRL_PREFIX)]
    linked = []
    for o in dt.objects:
        try:
            bpy.context.scene.collection.objects.link(o)
            linked.append(o)
        except RuntimeError:
            pass
    return linked


def eval_frame(fr, f0, alen):
    """渲染求值帧映射（动画循环在求值层——绕开 NLA 序列化坑）。"""
    return ((fr - f0) % alen) + 1


def iter_fcurves(action):
    """5.2+ Action 分层 API 兼容遍历。"""
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield cb.fcurves


def run_per_shot(script_path, tag, total, blender=BLENDER, timeout=280):
    """subprocess 每段独立进程（内存隔离）+ [tag] 行过滤输出。"""
    ok = 0
    for i in range(total):
        r = subprocess.run([blender, "-b", "-noaudio", "--factory-startup",
                            "--python", script_path, "--", "--shot", str(i)],
                           capture_output=True, text=True, timeout=timeout)
        out = (r.stdout or "") + (r.stderr or "")
        for line in out.splitlines():
            if line.startswith("[%s]" % tag):
                print(line, flush=True)
        if r.returncode == 0:
            ok += 1
    return ok
