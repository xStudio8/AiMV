# -*- coding: utf-8 -*-
"""从 UE 工程内 SourMiku 资产族导出 FBX（002 T020 一次性驱动）。

模块功能：加载 /Game/MV/_AnimProbe2/ 的 SourMiku 网格与舞蹈动画，用 UE 5.8 的
`AssetTools.export_assets(资产名列表, 导出目录)` 导出到
Assets/mv/pro/lib/char/mmd/pmx/SourMiku/SourMiku-fbx/，并把结果写成 JSON 报告
（Saved/MV/Log/<日期>/sourmiku_fbx_export.json）。只读导出：不修改、不重签
任何既有资产。

UE 5.8 API 备注（探针 export_api_probe.json + 运行时 docstring 确认）：
- `AssetTools.export_asset` 已移除；`export_assets(assets_to_export: list[str],
  export_path: str)`，第一参是完整资产名列表（如 /Game/...），不接受
  AssetExportTask 对象，文件名/扩展名由引擎决定，返回 None；
- `AssetExportTask` 属性集已变（无 replace_existing / use_default_value），
  本驱动不再使用 task 形式。
"""
import datetime
import json
import os
import time

import unreal

_TOOLS = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(_TOOLS)))

MESH = "/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516"
ANIM = "/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim"
OUT_DIR = os.path.join(
    PROJECT, "Assets", "mv", "pro", "lib", "char", "mmd", "pmx",
    "SourMiku", "SourMiku-fbx")


def _export(asset_path):
    if not unreal.EditorAssetLibrary.does_asset_exist(asset_path):
        raise RuntimeError("资产缺失: %s" % asset_path)
    # 精简 API 把 /Game/ 虚拟路径镜像到 export_path 下
    # （产物落 OUT_DIR/Game/MV/_AnimProbe2/<名>.fbx），文件名由引擎决定，
    # 因此递归扫描"资产名前缀 + 导出后新出现 + 非空"定位产物。
    since = time.time()
    unreal.AssetToolsHelpers.get_asset_tools().export_assets([asset_path], OUT_DIR)
    stem = os.path.splitext(os.path.basename(asset_path))[0]
    for root, _dirs, files in os.walk(OUT_DIR):
        for fn in sorted(files):
            if not fn.lower().startswith(stem.lower()):
                continue
            full = os.path.join(root, fn)
            if os.path.getsize(full) > 0 and os.path.getmtime(full) >= since - 2:
                return full
    raise RuntimeError("未产生导出产物: %s" % asset_path)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    results = {}
    error = ""
    try:
        for label, asset_path in (("mesh", MESH), ("anim", ANIM)):
            results[label] = {
                "asset": asset_path,
                "fbx": _export(asset_path),
                "ok": True,
            }
    except Exception as exc:
        error = repr(exc)

    # 报告无论成败都落盘（UE 内 print 不进重定向日志，文件是唯一可靠证据）。
    log_dir = os.path.join(
        PROJECT, "Saved", "MV", "Log",
        datetime.date.today().strftime("%Y%m%d"))
    os.makedirs(log_dir, exist_ok=True)
    report = os.path.join(log_dir, "sourmiku_fbx_export.json")
    with open(report, "w", encoding="utf-8") as f:
        json.dump({
            "exported_at": datetime.datetime.now().isoformat(),
            "results": results,
            "error": error,
        }, f, ensure_ascii=False, indent=2)
    print("[EXPORT] %s error=%s" % (report, error or "none"))
    if error:
        raise RuntimeError(error)


if __name__ == "__main__":
    main()
