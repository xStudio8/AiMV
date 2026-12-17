# -*- coding: utf-8 -*-
"""MV 管线日志 / 报告 / 中间文件统一落盘。

模块功能：把报告与中间文本统一写到 Saved/MV/Log/<日期>/，并提供路径解析与写入接口。
所有脚本产生的临时文本（结果报告、探针输出、运行日志）统一写到

    Saved/MV/Log/<YYYYMMDD>/

每天一个子目录，目录自动创建；定期整个日期目录删掉即可，不用逐次清理。
（根目录的 log/ 已迁移。旧环境变量 MV_LOG_ROOT 仍可覆盖。）
数据产物（PMX / VMD / FBX / PNG / MP4 / 贴图）不属于日志，仍留在各自的输出目录。

用法（Python）:
    from mv_log import report_path, write_report

    OUT = report_path("xxx_result.txt")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(...)

    write_report("xxx_result.txt", "\\n".join(lines))   # 一步写完

用法（bat / PowerShell，拿路径用）:
    python "<工程根>\Scripts\MV\mv_log.py" xxx.log

环境变量:
    MV_LOG_DATE    覆盖日期目录名（默认当天 %Y%m%d，例如 20261104）
    MV_LOG_UNIQUE  设为 1 时文件名加 HHMMSS 前缀，每次运行都留独立文件
    MV_LOG_ROOT    覆盖根目录（默认 <项目>/Saved/MV/Log）
"""

import inspect
import os
import re
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_STAGE_RE = re.compile(r"[\\/]workflow[\\/](s\d\d[_\-][^\\/]+)[\\/]", re.IGNORECASE)


def log_root():
    return os.environ.get("MV_LOG_ROOT") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(_HERE))), "Saved", "MV", "Log")


def stage_from_caller(default="misc"):
    """从调用方脚本路径推断阶段子目录名（workflow/sNN_xxx → sNN_xxx）。

    调用方不在 workflow 阶段目录下时返回 default。跳过本模块自身的栈帧。
    """
    for info in inspect.stack():
        f = info.filename
        if not f or os.path.normcase(os.path.abspath(f)) == os.path.normcase(_HERE):
            continue
        m = _STAGE_RE.search(f.replace("/", "\\"))
        if m:
            return m.group(1)
    return default


def log_dir(create=True, stage=None):
    day = os.environ.get("MV_LOG_DATE") or time.strftime("%Y%m%d")
    path = os.path.join(log_root(), day)
    if stage:
        path = os.path.join(path, stage)
    if create:
        os.makedirs(path, exist_ok=True)
    return path


def report_path(name, create=True, stage=None):
    """返回 <log_root>/<YYYYMMDD>/<阶段>/<name>，并自动建好目录。

    阶段子目录默认从调用方脚本路径推断（调用方在 workflow/sNN_xxx 下则用该阶段，
    否则落 misc/）；显式传 stage 可覆盖。MV_LOG_STAGE=0 可关闭阶段分层。
    """
    if stage is None:
        stage = "" if os.environ.get("MV_LOG_STAGE") == "0" else stage_from_caller()
    path = log_dir(create, stage=stage)
    if os.environ.get("MV_LOG_UNIQUE") == "1":
        name = "%s_%s" % (time.strftime("%H%M%S"), name)
    return os.path.join(path, name)


def write_report(name, text, encoding="utf-8", stage=None):
    """写入报告并返回实际路径；日期/阶段目录不存在时自动创建。"""
    path = report_path(name, stage=stage)
    with open(path, "w", encoding=encoding) as f:
        f.write(text)
    return path


def write_text(name, lines, encoding="utf-8", stage=None):
    """写纯文本报告（接受 list/tuple 或含换行的字符串），返回实际路径。"""
    if isinstance(lines, (list, tuple)):
        lines = "\n".join(lines)
    path = report_path(name, stage=stage)
    with open(path, "w", encoding=encoding) as f:
        f.write(lines)
    return path


def ensure_import_path():
    """UE commandlet 下脚本目录未必在 sys.path 里，需要时手动补一次。"""
    import sys
    mv_root = os.path.dirname(_HERE)
    if mv_root not in sys.path:
        sys.path.insert(0, mv_root)
    return mv_root


if __name__ == "__main__":
    import sys
    print(report_path(sys.argv[1] if len(sys.argv) > 1 else "run.log", create=False))
