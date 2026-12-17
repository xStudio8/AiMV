# -*- coding: utf-8 -*-
"""
MV 制作流水线 · 歌曲驱动编排器

模块功能：按歌曲名把 S0..S6 串成一次可裁剪的 MV 制作流程，默认跑到 S4
（序列验收）；S5/S6 本阶段只占位跳过，不触发 MRQ。纯 Python，不 import
unreal，不启动 UE commandlet，可在无 UE 环境下做契约校验与演练。

用法（Scripts/MV 下）:
  python pipelines/orchestration/mv_pipeline_song.py --song 彩虹节拍
  python pipelines/orchestration/mv_pipeline_song.py --song 彩虹节拍 --stop-after S2 --skip S1 --dry
"""
import argparse
import glob
import os
import subprocess
import sys

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

STAGES = ("S0", "S1", "S2", "S3", "S4", "S5", "S6")
STAGE_LABELS = {
    "S0": "结构解析",
    "S1": "角色造型",
    "S2": "动画准备",
    "S3": "段落编排",
    "S4": "序列验收",
    "S5": "渲染成片",
    "S6": "报告归档",
}
DEFAULT_STOP_AFTER = "S4"

_SECTIONS_DIR = os.path.join(_MV, "workflow", "s01_preprod", "examples")
_PRESET_DIR = os.path.join(_MV, "asset", "config", "character_presets")
# 彩虹节拍的段落表是 examples 下的通用文件名，其余歌曲用 <歌名>.json
_SECTIONS_ALIASES = {"彩虹节拍": "sections.json"}


def _sections_path(song):
    return os.path.join(_SECTIONS_DIR, _SECTIONS_ALIASES.get(song, song + ".json"))


def _preset_path(song):
    return os.path.join(_PRESET_DIR, song + ".json")


def _report(stage, ok, detail):
    print("[SONGPIPE] stage=%s verdict=%s detail=%s" % (
        stage, "PASS" if ok else "FAIL", detail))


try:
    from contract.paths import UE_CMD as _UE_CMD_DEF, UPROJECT as _UPROJECT_DEF
except Exception:
    _UE_CMD_DEF = ""
    _UPROJECT_DEF = os.path.join(os.path.abspath(os.path.join(_MV, "..", "..")),
                                 "VirtualStudio.uproject")
_UE = os.environ.get("MV_UE_CMD") or _UE_CMD_DEF
_UPROJECT = os.environ.get("MV_UPROJECT") or _UPROJECT_DEF
_LOGROOT = os.path.abspath(os.path.join(_MV, "..", "..", "Saved", "MV", "Log"))
_LOGDIR = os.path.abspath(os.path.join(_MV, "..", "..", "Saved", "MV", "Log", "misc"))


def _run_ue(script, env_extra=None, timeout=600):
    env = dict(os.environ)
    env.update(env_extra or {})
    try:
        proc = subprocess.run(
            [_UE, _UPROJECT, "-run=pythonscript", "-script=" + script,
             "-nullrhi", "-unattended", "-nopause"],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            universal_newlines=True, timeout=timeout)
    except Exception as e:
        return False, "UE 启动失败: %s: %s" % (type(e).__name__, e)
    out = proc.stdout or ""
    if "executed with errors" in out:
        tail = [l for l in out.splitlines() if "Error:" in l][-2:]
        return False, "UE 脚本异常: %s" % " | ".join(tail)
    return True, "UE 脚本完成 (exit=%s)" % proc.returncode


def _latest_report(pattern):
    # pattern 需自带 "**/" 前缀：报告现落 Log/<日期>/<阶段>/ 两级结构
    files = sorted(glob.glob(os.path.join(_LOGROOT, "**", pattern),
                             recursive=True), key=os.path.getmtime)
    return files[-1] if files else ""


def _read_tail(path, marker):
    if not path:
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if marker in line:
                return line.strip()
    return ""


def plan_stages(stop_after, skip=()):
    """返回 [S0..stop_after] 去掉 skip 后的阶段列表。"""
    stop = STAGES.index(stop_after) if stop_after in STAGES else len(STAGES) - 1
    skipped = set(skip or ())
    return [s for s in STAGES[:stop + 1] if s not in skipped]


def dispatch_stage(song, stage, real=False):
    """执行单个阶段，返回 True/False；结果以 [SONGPIPE] 行输出。"""
    if stage == "S0":
        path = _sections_path(song)
        if not os.path.isfile(path):
            _report(stage, False, "段落表缺失: %s" % path)
            return False
        from contract import sections
        try:
            d = sections.load(path)
        except (sections.SectionsError, OSError) as e:
            _report(stage, False, str(e))
            return False
        errs = sections.validate(d)
        if errs:
            _report(stage, False, "; ".join(errs))
            return False
        _report(stage, True, "段落校验通过: %d 段" % len(d["sections"]))
        return True

    if stage == "S1":
        path = _preset_path(song)
        if not os.path.isfile(path):
            _report(stage, False, "角色预设缺失: %s" % path)
            return False
        from contract import character_preset
        try:
            character_preset.load_character_preset(path)
        except (character_preset.PresetError, OSError, ValueError) as e:
            _report(stage, False, str(e))
            return False
        if not real:
            _report(stage, True, "角色预设有效（未执行 UE 参数写入）")
            return True
        script = os.path.join(_MV, "workflow", "s02_model", "character", "apply_preset_headless.py")
        ok, detail = _run_ue(script, {"MV_SONG": song})
        rp = _latest_report(os.path.join("*", "S1_CharacterPreset_*.txt"))
        verdict = _read_tail(rp, '"verdict"')
        if verdict:
            detail += "; " + verdict.strip().rstrip(",")
        _report(stage, ok, detail)
        return ok

    if stage == "S2":
        # 动画准备：校验该歌角色预设引用的 mesh 资产存在（UE 侧），不在此生成。
        # 无 --real 时只校验数据契约，明确标注"未校验 UE 资产"，不伪装成已验证。
        if not real:
            _report(stage, True, "动画资产未校验（需要 --real 连 UE 确认 mesh/动作）")
            return True
        path = _preset_path(song)
        if not os.path.isfile(path):
            _report(stage, False, "角色预设缺失，无法定位动画骨架: %s" % path)
            return False
        from contract import character_preset
        try:
            p = character_preset.load_character_preset(path)
        except (character_preset.PresetError, OSError, ValueError) as e:
            _report(stage, False, str(e))
            return False
        script = os.path.join(_MV, "qa", "verify_ue_assets.py")
        ok, detail = _run_ue(script, {"MV_SONG": song})
        _report(stage, ok, "UE 资产校验: %s (mesh=%s)" % (detail, p.base_asset))
        return ok

    if stage == "S3":
        if not real:
            _report(stage, True, "段落编排未重建（需要 --real）")
            return True
        script = os.path.join(_MV, "pipelines", "sections", "mv_pipeline_sections_batch.py")
        ok, detail = _run_ue(script, {"MV_MIN_COMMIT_GB": "0.5"})
        _report(stage, ok, detail)
        return ok

    if stage == "S4":
        if not real:
            _report(stage, True, "序列验收未重跑（需要 --real）")
            return True
        script = os.path.join(_MV, "qa", "verify_multi_song_assets.py")
        ok, detail = _run_ue(script)
        rp = _latest_report(os.path.join("*", "multi_song_asset_verify.txt"))
        verdict = _read_tail(rp, "TOTAL ")
        if verdict:
            detail += "; " + verdict
        ok = ok and "FAIL=0" in verdict
        _report(stage, ok, detail)
        return ok

    if stage == "S5":
        if not real:
            _report(stage, True, "渲染未执行（需要 --real 才调用 MRQ）")
            return True
        # 渲染：校验渲染配置 + 调用 render_mv.py 的 MRQ 链路（不在本编排器内直接渲）
        import importlib
        try:
            if os.path.join(_MV, "workflow", "s11_render") not in sys.path:
                sys.path.insert(0, os.path.join(_MV, "workflow", "s11_render"))
            os.environ["MV_SONG"] = song
            import render_config as rc
            rc = importlib.reload(rc)
            seq = rc.SONG_MASTER.get(song)
        except Exception as e:
            _report(stage, False, "渲染配置加载失败: %s" % e)
            return False
        if not seq:
            _report(stage, False, "该歌未配置 SONG_MASTER，无法渲染")
            return False
        script = os.path.join(_MV, "ue", "render_mv.py")
        ok, detail = _run_ue(script, {"MV_SONG": song}, timeout=3600)
        _report(stage, ok, "MRQ 渲染: %s (seq=%s)" % (detail, seq))
        return ok

    if stage == "S6":
        # 报告归档：汇总 Saved/MV/Log 下本次各阶段报告到一份总索引（纯文件操作）
        import glob as _glob
        reports = sorted(_glob.glob(os.path.join(_LOGDIR, "**", "*"), recursive=True))
        reports = [r for r in reports if os.path.isfile(r) and song in os.path.basename(r)]
        idx = os.path.join(_LOGDIR, song + "_report_index.txt")
        os.makedirs(os.path.dirname(idx), exist_ok=True)  # 日志目录可能尚未创建
        with open(idx, "w", encoding="utf-8") as f:
            f.write("song=%s\nreports=%d\n" % (song, len(reports)))
            f.write("\n".join(reports))
        _report(stage, True, "报告索引: %s (%d 份)" % (idx, len(reports)))
        return True

    _report(stage, False, "未知阶段: %s" % stage)
    return False


def main(argv=None, run_stage=None):
    """编排入口：成功返回 0，任一阶段失败即停并返回 1。"""
    p = argparse.ArgumentParser(description="歌曲驱动 MV 编排器")
    p.add_argument("--song", required=True, help="歌曲名")
    p.add_argument("--stop-after", choices=STAGES, default=DEFAULT_STOP_AFTER,
                   help="跑到哪个阶段为止（含），默认 S4")
    p.add_argument("--skip", default="", help="逗号分隔的跳过阶段，如 S1,S2")
    p.add_argument("--dry", action="store_true", help="只打印计划，不执行")
    p.add_argument("--real", action="store_true", help="真实调用 UE commandlet 执行 S1/S3/S4")
    args = p.parse_args(argv)

    skip = tuple(s.strip() for s in args.skip.split(",") if s.strip())
    planned = plan_stages(args.stop_after, skip)

    if args.dry:
        for stage in planned:
            print("[SONGPIPE] DRY stage=%s label=%s" % (stage, STAGE_LABELS[stage]))
        return 0

    for stage in planned:
        runner = run_stage or (lambda s, st: dispatch_stage(s, st, args.real))
        ok = bool(runner(args.song, stage))
        if run_stage is not None:
            _report(stage, ok, "injected run_stage")
        if not ok:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
