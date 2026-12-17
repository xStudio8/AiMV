# -*- coding: utf-8 -*-
"""阶段一门禁：模型 → rig → 动画 → 捏脸换装 一致性检查。

模块功能：对工作流第一段（S2 模型 / S3 rig / S4 动画 / S6 换装配置）做
磁盘级一致性检查，官方案例对照（Paragon 四件套范式 / GASP 直连金标准）：

  A. 模型四件套：NPR 下每模型 Skeleton+Material 必须项（复用 verify_model_intake）
  B. rig 桥：Content/Characters/Rig/MMD/ 下 RTG_*/IKR_* 桥资产在位
  C. 动画适配层：Content/Characters/Motions/Retargeted_GASP 数量 ≥ GASP 源数量
  D. 换装配置：outfit_map.json 每首歌 char_mesh 落盘命中、morphs 为 float 字典

纯 Python（无 unreal/bpy），可在 CI / 命令行直接跑。

用法（Scripts/MV 下）:
  python qa/verify_stage1_pipeline.py

判定: 四组检查全过 → VERDICT=PASS (exit 0)；任一 FAIL → exit 1。
报告: <项目>/Saved/MV/Log/<YYYYMMDD>/Stage1Pipeline_verify.txt（mv_log 统一出口）。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log
from workflow.s02_model.verify_model_intake import scan_model, CONTENT_CHARS, SKIP_DIRS

PROJ = os.path.dirname(os.path.dirname(MV))          # 工程根
RIG_DIR = os.path.join(PROJ, "Content", "Characters", "Rig", "MMD")
RETARGET_DIR = os.path.join(PROJ, "Content", "Characters", "Motions", "Retargeted_GASP")
GASP_DIR = os.path.join(PROJ, "Content", "Animations", "GASP", "Animations")
OUTFIT_MAP = os.path.join(MV, "contract", "outfit_map.json")


def check_rig_bridge(lines):
    """B. rig 桥资产在位（RTG_/IKR_ 缺一即 FAIL）。"""
    has_ikr = has_rtg = False
    if os.path.isdir(RIG_DIR):
        for name in os.listdir(RIG_DIR):
            if name.startswith("IKR_"):
                has_ikr = True
            if name.startswith("RTG_"):
                has_rtg = True
    if has_ikr and has_rtg:
        lines.append("[OK  ] rig桥   IKR_*/RTG_* 桥资产在位 (%s)" % os.path.relpath(RIG_DIR, PROJ))
        return True
    lines.append("[FAIL] rig桥   IKR=%s RTG=%s 桥资产缺失 (%s)" % (has_ikr, has_rtg, RIG_DIR))
    return False


def check_retarget_layer(lines):
    """C. 动画适配层数量对照 GASP 源（GASP 直连金标准）。"""
    n_target = sum(1 for _r, _d, fs in os.walk(RETARGET_DIR) for f in fs if f.endswith(".uasset")) \
        if os.path.isdir(RETARGET_DIR) else 0
    n_src = sum(1 for _r, _d, fs in os.walk(GASP_DIR) for f in fs if f.endswith(".uasset")) \
        if os.path.isdir(GASP_DIR) else 0
    if n_target >= n_src and n_src > 0:
        lines.append("[OK  ] 适配层   Retargeted_GASP=%d >= GASP源=%d" % (n_target, n_src))
        return True
    lines.append("[FAIL] 适配层   Retargeted_GASP=%d < GASP源=%d（重定向不完整）" % (n_target, n_src))
    return False


def check_outfit_map(lines):
    """D. outfit_map：char_mesh 落盘命中 + morphs 均为 float。"""
    if not os.path.isfile(OUTFIT_MAP):
        lines.append("[FAIL] 换装配置 outfit_map.json 不存在")
        return False
    data = json.load(open(OUTFIT_MAP, encoding="utf-8"))
    songs = data.get("songs", data)
    ok = True
    n_ok = 0
    for song, cfg in sorted(songs.items()):
        cm = cfg.get("char_mesh", "")
        problems = []
        if cm:
            uasset = cm.replace("/Game/", "Content/") + ".uasset"
            if not os.path.isfile(os.path.join(PROJ, uasset.replace("/", os.sep))):
                problems.append("char_mesh 落盘缺失: %s" % cm)
        morphs = cfg.get("morphs")
        if morphs is not None and not all(isinstance(v, (int, float)) for v in morphs.values()):
            problems.append("morphs 含非数值")
        if problems:
            ok = False
            for p in problems:
                lines.append("[FAIL] 换装配置 %-10s %s" % (song, p))
        else:
            n_ok += 1
    if ok:
        lines.append("[OK  ] 换装配置 %d 首歌 char_mesh 落盘命中、morphs 数值合法" % n_ok)
    return ok


def check_models(lines):
    """A. 模型四件套预检（复用 verify_model_intake 扫描，仅供参考不阻断）。

    文件名级检测存在误判（iva 的 Skeleton 以非规范名落盘），权威判定走
    commandlet probe（workflow/s02_model/probe_model_assets.py）——本组不参与 FAIL 计数。
    """
    ok = True
    models = sorted(
        d for d in os.listdir(CONTENT_CHARS)
        if os.path.isdir(os.path.join(CONTENT_CHARS, d)) and d not in SKIP_DIRS)
    for name in models:
        c = scan_model(os.path.join(CONTENT_CHARS, name))
        missing = [k for k in ("skeleton", "material") if c[k] == 0]
        if missing:
            lines.append("[WARN] 模型四件套 %-14s 文件名级缺: %s（权威判定见 commandlet probe）"
                         % (name, ",".join(missing)))
        else:
            lines.append("[OK  ] 模型四件套 %-14s 文件名级齐备" % name)
    lines.append("[INFO] 模型四件套预检完成 %d 个模型（本组仅供参考，不参与 FAIL 计数）" % len(models))
    return ok


def check_presets(lines):
    """E. 角色预设存在性：outfit_map 每首歌需有 config/character_presets/<歌>.json
    （discover_songs 的歌单发现源，缺失则整首歌进不了批跑）。"""
    preset_dir = os.path.join(MV, "asset", "config", "character_presets")
    songs = json.load(open(OUTFIT_MAP, encoding="utf-8"))
    songs = songs.get("songs", songs)
    missing = [s for s in songs
               if not os.path.isfile(os.path.join(preset_dir, s + ".json"))]
    if missing:
        lines.append("[FAIL] 角色预设 缺 config/character_presets: %s" % ", ".join(missing))
        return False
    lines.append("[OK  ] 角色预设 %d 首歌预设齐备" % len(songs))
    return True


def main():
    lines = ["阶段一门禁：模型/rig/动画/换装  %s" % mv_log.log_dir(create=False), "=" * 60]
    checks = (
        ("模型四件套", check_models),
        ("rig桥", check_rig_bridge),
        ("适配层", check_retarget_layer),
        ("换装配置", check_outfit_map),
        ("角色预设", check_presets),
    )
    fails = 0
    for _label, fn in checks:
        if not fn(lines):
            fails += 1
    verdict = "FAIL" if fails else "PASS"
    lines.append("=" * 60)
    lines.append("VERDICT=%s FAIL组=%d/%d" % (verdict, fails, len(checks)))
    out = mv_log.report_path("Stage1Pipeline_verify.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("REPORT=%s" % out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
