# -*- coding: utf-8 -*-
"""Content 全量资产审计（UE commandlet）。

对 /Game 下全部资产做:
  1. 资产注册表扫描（同步）
  2. 逐文件加载校验（try/except，失败/异常计入报告）
  3. 统计各顶层目录资产数与失败分布

用法:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script="Scripts/MV/qa/audit_content_assets.py" -unattended -nopause -nullrhi -stdout
输出: Saved/MV/Log/<日期>/content_audit.txt
"""
import io
import os
import time
import traceback

import unreal

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))  # -> 工程根
import mv_log
OUTDIR = mv_log.log_dir(stage="qa")
import sys
sub = next((a for a in sys.argv if a.startswith("--sub=")), None)
if sub:
    sub = sub.split("=", 1)[1]

OUT = os.path.join(OUTDIR, "content_audit.txt")
if sub:
    OUT = os.path.join(OUTDIR, "content_audit_%s.txt" % sub)
L = ["Content 资产审计  %s" % time.strftime("%Y-%m-%d %H:%M:%S"), "=" * 78]

# --sub=<顶层目录>: 只审某个子目录（分进程跑, 避免全量加载 OOM）；未设置=全部
if sub:
    scan_root = "/Game/" + sub
else:
    scan_root = "/Game"
registry = unreal.AssetRegistryHelpers.get_asset_registry()
# 只扫描目标子目录: 全量 /Game 注册表元数据就要 1.5GB+, 小内存环境必崩
registry.scan_paths_synchronous([scan_root], True)
assets = registry.get_assets_by_path(scan_root, True)
L.append("扫描范围: %s | 注册表资产总数: %d" % (scan_root, len(assets)))

TOP = "/Game/"  # 顶层目录统计
stat = {}
fails = []
by_top_ok = {}
by_top_fail = {}

n = 0
t0 = time.time()
SCAN_ONLY = os.environ.get("MV_AUDIT_SCANONLY") == "1"
for a in assets:
    # AssetData -> 包名 /Game/xxx/yyy
    pkg = str(a.package_name)
    if pkg.startswith("/Game/__ExternalActors") or pkg.startswith("/Game/__ExternalObjects"):
        continue  # 流式外部 actor 由关卡持有, 单独加载无意义
    n += 1
    top = pkg.split("/")[2] if pkg.count("/") >= 2 else "(root)"
    try:
        if SCAN_ONLY:
            # 注册表级校验: 磁盘文件存在性（不加载, 低内存）
            rel = pkg[len("/Game/"):].replace("/", os.sep)
            uasset = os.path.join(PROJ, "Content", rel + ".uasset")
            umap = os.path.join(PROJ, "Content", rel + ".umap")
            if not os.path.exists(uasset) and not os.path.exists(umap):
                raise RuntimeError("磁盘文件缺失: %s(.uasset/.umap 均无)" % rel)
            by_top_ok[top] = by_top_ok.get(top, 0) + 1
            continue
        # 崩溃诊断: 逐资产留痕, OOM 时能定位是哪个资产把提交内存打爆
        # （print/unreal.log 均会被 commandlet 缓冲, 故独立落盘+flush）
        progress = os.path.join(OUTDIR, "audit_progress.txt")
        with open(progress, "a", encoding="utf-8") as pf:
            pf.write("%d: %s\n" % (n, pkg))
        obj = unreal.EditorAssetLibrary.load_asset(pkg)
        if obj is None:
            raise RuntimeError("load returned None")
        # 检查完立即卸载, 控制常驻内存（小批量模式核心）
        unreal.EditorAssetLibrary.unload_asset(obj)
        by_top_ok[top] = by_top_ok.get(top, 0) + 1
    except Exception as e:
        by_top_fail[top] = by_top_fail.get(top, 0) + 1
        fails.append("%s : %s" % (pkg, e))
    stat[top] = stat.get(top, 0) + 1
    if not SCAN_ONLY and n % 20 == 0:
        unreal.SystemLibrary.collect_garbage()  # 小批量模式: 高频 GC 防 OOM
    if n % 2000 == 0:
        L.append("  ...进度 %d/%d (%.0fs)" % (n, len(assets), time.time() - t0))

L.append("=" * 78)
L.append("%-28s %8s %8s" % ("顶层目录", "OK", "FAIL"))
for top in sorted(stat):
    okn = by_top_ok.get(top, 0)
    failn = by_top_fail.get(top, 0)
    if failn or okn:
        L.append("%-28s %8d %8d" % (top, okn, failn))
L.append("-" * 78)
L.append("加载失败明细 (%d):" % len(fails))
L.extend("  " + f for f in fails) if fails else L.append("  (无)")
L.append("=" * 78)
L.append("AUDIT %s | checked=%d fails=%d %.0fs" % (
    "PASS" if not fails else "FAIL", n, len(fails), time.time() - t0))
unreal.log("[Audit] done fails=%d" % len(fails))
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
