# -*- coding: utf-8 -*-
"""多歌曲批量 MV 工作流入口（纯 Python，模块级不 import unreal）。

模块功能：逐首歌执行 S0..S4 五项真实契约/资产检查，可选调用 UE commandlet
复核多歌曲资产，并把结论写成 mv-report/v1 报告。

用法（Scripts/MV 下）:
  python pipelines/orchestration/mv_pipeline_batch.py --list
  python pipelines/orchestration/mv_pipeline_batch.py [--songs 彩虹节拍,青云之恋] [--real] [--dry]
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PROJECT = os.path.abspath(os.path.join(_MV, "..", ".."))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

import mv_log

STAGES = ("S0", "S1", "S2", "S3", "S4")
LABELS = {"S0": "结构", "S1": "预设", "S2": "动画", "S3": "序列", "S4": "音乐"}
SECTIONS_ALIASES = {"彩虹节拍": "sections.json"}
try:
    from contract.paths import UE_CMD as _UE_CMD
except Exception:
    _UE_CMD = ""
UE_CMD = os.environ.get("MV_UE_CMD") or _UE_CMD
TOTAL_RE = re.compile(r"TOTAL OK=(\d+) FAIL=(\d+)")

SCHEMA = "mv-song-checks/v1"
VERSION = 1
KNOWN_KINDS = frozenset((
    "sections_valid", "preset_valid", "anim_assets", "sequence_assets", "music_asset"))
DEFAULT_CHECKS_PATH = os.path.join(_MV, "contract", "song_checks.json")
DEFAULT_CHECKS = [
    {"id": "S0", "stage": "S0", "kind": "sections_valid", "label": "结构"},
    {"id": "S1", "stage": "S1", "kind": "preset_valid", "label": "预设"},
    {"id": "S2", "stage": "S2", "kind": "anim_assets", "label": "动画"},
    {"id": "S3", "stage": "S3", "kind": "sequence_assets", "label": "序列"},
    {"id": "S4", "stage": "S4", "kind": "music_asset", "label": "音乐"},
]


def _validate_check(item, where):
    if not isinstance(item, dict):
        raise ValueError("%s: check must be an object" % where)
    for key in ("id", "stage", "kind", "label"):
        if not isinstance(item.get(key), str) or not item[key]:
            raise ValueError("%s: missing or invalid %s" % (where, key))
    if item["kind"] not in KNOWN_KINDS:
        raise ValueError("%s: unknown kind %r" % (where, item["kind"]))


def _validate_override(override, where):
    if not isinstance(override, dict):
        raise ValueError("%s: override must be an object" % where)
    unknown = set(override) - {"skip", "checks", "expect"}
    if unknown:
        raise ValueError("%s: unknown override keys %s" % (where, sorted(unknown)))
    if "skip" in override:
        skip = override["skip"]
        if not isinstance(skip, list) or not all(isinstance(x, str) for x in skip):
            raise ValueError("%s: skip must be a list of ids" % where)
    if "checks" in override:
        checks = override["checks"]
        if not isinstance(checks, list) or not checks:
            raise ValueError("%s: checks must be a nonempty list" % where)
        for i, item in enumerate(checks):
            _validate_check(item, "%s.checks[%d]" % (where, i))
    if "expect" in override:
        expect = override["expect"]
        if not isinstance(expect, dict):
            raise ValueError("%s: expect must be an object" % where)
        for sid, vals in expect.items():
            if not isinstance(vals, dict):
                raise ValueError("%s.expect[%s]: must be an object" % (where, sid))


def load_song_checks(path=None):
    """加载并校验歌曲检查配置；schema/version/条目/覆盖项任一非法即抛 ValueError。"""
    with open(path or DEFAULT_CHECKS_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    if not isinstance(cfg, dict):
        raise ValueError("song checks config must be an object")
    if cfg.get("schema") != SCHEMA:
        raise ValueError("schema mismatch: %r" % cfg.get("schema"))
    if cfg.get("version") != VERSION:
        raise ValueError("version mismatch: %r" % cfg.get("version"))
    defaults = cfg.get("defaults")
    if not isinstance(defaults, list) or not defaults:
        raise ValueError("defaults must be a nonempty list")
    for i, item in enumerate(defaults):
        _validate_check(item, "defaults[%d]" % i)
    songs = cfg.get("songs")
    if not isinstance(songs, dict):
        raise ValueError("songs must be an object")
    for song, override in songs.items():
        _validate_override(override, "songs[%s]" % song)
    return cfg


def config_for(song, cfg):
    """返回歌曲有效检查项：默认项减去 skip，叠加 checks 替换与 expect 期望值。"""
    override = cfg.get("songs", {}).get(song)
    if not override:
        return [dict(c) for c in cfg["defaults"]]
    checks = override.get("checks", cfg["defaults"])
    skip = set(override.get("skip", []))
    effective = [dict(c) for c in checks if c["id"] not in skip]
    expect = override.get("expect", {})
    for check in effective:
        if check["id"] in expect:
            merged = dict(check.get("expect") or {})
            merged.update(expect[check["id"]])
            check["expect"] = merged
    return effective


def discover_songs(mv_root):
    """从 config/character_presets/*.json 发现歌曲名（README.md 等非 json 自动排除）。"""
    preset_dir = os.path.join(mv_root, "asset", "config", "character_presets")
    if not os.path.isdir(preset_dir):
        return []
    return sorted(
        os.path.splitext(name)[0] for name in os.listdir(preset_dir)
        if name.endswith(".json") and os.path.isfile(os.path.join(preset_dir, name)))


def _song_paths(project_root, mv_root, song):
    return {
        "sections": os.path.join(
            mv_root, "workflow", "s01_preprod", "examples",
            SECTIONS_ALIASES.get(song, song + ".json")),
        "preset": os.path.join(mv_root, "asset", "config", "character_presets", song + ".json"),
        "gasp_dir": os.path.join(project_root, "Content", "Animations", "GASP", "Animations"),
        "seq_dir": os.path.join(project_root, "Content", "MV", "Sequences", song),
        "music": os.path.join(project_root, "Content", "MV", "Music", song + "音频.uasset"),
    }


def game_path_to_disk(game_path, project_root):
    """/Game/X/Y → <project_root>/Content/X/Y.uasset。"""
    rel = game_path[len("/Game/"):] if game_path.startswith("/Game/") else game_path.lstrip("/")
    return os.path.join(project_root, "Content", *rel.split("/")) + ".uasset"


def _dance_anim_from_pipeline(mv_root):
    """从 mv_pipeline.py 的 CONFIG_MMD 读取 DANCE_ANIM（模块级无 unreal 依赖）。"""
    path = os.path.join(mv_root, "mv_pipeline.py")
    spec = importlib.util.spec_from_file_location("_mv_pipeline_config", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CONFIG_MMD["DANCE_ANIM"]


def _uassets(root, prefix=None):
    if not os.path.isdir(root):
        return []
    found = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".uasset") and (prefix is None or name.startswith(prefix)):
                found.append(os.path.join(dirpath, name))
    return found


def _result(stage, ok, detail, label=None):
    return {"stage": stage, "label": label or LABELS[stage], "ok": bool(ok), "detail": detail}


def _check_sections_valid(ctx, expect):
    sections = ctx["sections"]
    try:
        data = sections.load(ctx["paths"]["sections"])
        errs = sections.validate(data)
    except (sections.SectionsError, OSError, ValueError) as exc:
        return False, "段落表读取失败: %s" % exc
    sections_count = len(data.get("sections", []))
    if errs:
        return False, "段落校验失败: %s" % "; ".join(errs)
    ctx["data"] = data
    ctx["sections_count"] = sections_count
    detail = "段落校验通过: %d 段" % sections_count
    want = expect.get("sections")
    if want is not None and sections_count != want:
        return False, "%s (expected sections=%d)" % (detail, want)
    return True, detail


def _check_preset_valid(ctx, expect):
    character_preset = ctx["character_preset"]
    try:
        preset = character_preset.load_character_preset(ctx["paths"]["preset"])
    except (character_preset.PresetError, OSError, ValueError) as exc:
        return False, "预设读取失败: %s" % exc
    ctx["base_asset"] = preset.base_asset
    return True, "preset_id=%s base_asset=%s" % (preset.preset_id, preset.base_asset)


def _check_anim_assets(ctx, expect):
    paths = ctx["paths"]
    gasp_ok = os.path.isdir(paths["gasp_dir"])
    gasp_count = len(_uassets(paths["gasp_dir"]))
    anim_disk = game_path_to_disk(ctx["dance_anim"], ctx["project_root"])
    anim_ok = os.path.isfile(anim_disk)
    return (gasp_ok and anim_ok,
            "GASP目录=%s uasset=%d DANCE_ANIM=%s -> %s" % (
                "OK" if gasp_ok else "MISSING", gasp_count, ctx["dance_anim"],
                "OK" if anim_ok else "MISSING"))


def _check_sequence_assets(ctx, expect):
    if ctx["sections_count"] is None or not ctx["base_asset"]:
        return False, "依赖 S0/S1 未通过，无法核对序列"
    base_asset = ctx["base_asset"]
    # 契约单一事实源: contract/sections.py master_seq_path（剥 SKM_/SK_ 前缀与 _Apose 后缀）
    from contract.sections import model_name_from_mesh
    model_name = model_name_from_mesh(base_asset)
    expected = "MV_Master_" + model_name
    seq_dir = ctx["paths"]["seq_dir"]
    masters = _uassets(seq_dir, "MV_Master_")
    found = [p for p in masters if os.path.basename(p) == expected + ".uasset"]
    secs = {os.path.basename(p)[:-len(".uasset")].lower()
            for p in _uassets(seq_dir, "SEC_")}
    need = {"sec_%s" % s["id"].lower() for s in ctx["data"]["sections"]}
    missing = sorted(need - secs)
    ok = bool(found) and not missing
    return ok, "master=%s found=%s SEC_need=%d/%d extras=%d missing=%s" % (
        expected, os.path.basename(found[0]) if found else "MISSING",
        len(need) - len(missing), len(need), len(secs) - len(need), missing)


def _check_music_asset(ctx, expect):
    music = ctx["paths"]["music"]
    ok = os.path.isfile(music)
    return ok, music if ok else "MISSING: %s" % music


CHECK_DISPATCH = {
    "sections_valid": _check_sections_valid,
    "preset_valid": _check_preset_valid,
    "anim_assets": _check_anim_assets,
    "sequence_assets": _check_sequence_assets,
    "music_asset": _check_music_asset,
}


def _run_checks(song, project_root, mv_root, dance_anim, checks):
    from contract import sections, character_preset

    ctx = {
        "paths": _song_paths(project_root, mv_root, song),
        "project_root": project_root,
        "dance_anim": dance_anim,
        "sections": sections,
        "character_preset": character_preset,
        "data": None,
        "sections_count": None,
        "base_asset": None,
    }
    results = []
    for check in checks:
        ok, detail = CHECK_DISPATCH[check["kind"]](ctx, check.get("expect") or {})
        results.append(_result(check["stage"], ok, detail, check.get("label")))
    return results


def check_song(song, project_root, mv_root, dance_anim, checks=None, cfg=None):
    """执行单首歌检查；checks/cfg 省略时保持 S0..S4 五项默认行为。"""
    if checks is None and cfg is not None:
        checks = config_for(song, cfg)
    if checks is None:
        checks = DEFAULT_CHECKS
    return _run_checks(song, project_root, mv_root, dance_anim, checks)


def summarize(results_by_song, ue=None, sources=None):
    """汇总逐歌检查为报告要素；verdict 只在全部检查通过且 UE FAIL=0 时为 PASS。"""
    flat = {}
    songs_payload = []
    by_stage = {stage: {"PASS": 0, "FAIL": 0} for stage in STAGES}
    for song, checks in results_by_song:
        songs_payload.append({
            "song": song,
            "checks": checks,
            "verdict": "PASS" if all(c["ok"] for c in checks) else "FAIL",
        })
        for check in checks:
            level = "PASS" if check["ok"] else "FAIL"
            flat["%s:%s" % (song, check["stage"])] = level
            by_stage.setdefault(check["stage"], {"PASS": 0, "FAIL": 0})[level] += 1
    if ue is not None:
        flat["UE:multi_song_assets"] = "PASS" if ue.get("fail") == 0 else "FAIL"
    n_pass = sum(1 for v in flat.values() if v == "PASS")
    n_fail = sum(1 for v in flat.values() if v == "FAIL")
    verdict = "PASS" if flat and n_fail == 0 else "FAIL"
    return {
        "payload": {"songs": songs_payload, "checks": flat, "ue": ue},
        "verdict": verdict,
        "counts": {"songs": len(results_by_song), "PASS": n_pass, "FAIL": n_fail,
                   "by_stage": by_stage},
        "sources": list(sources or []),
    }


def _run_ue_verify(project_root, mv_root, run_start):
    """跑一次 UE commandlet 并读本次新写的报告；命令失败绝不返回伪造结果。"""
    script = os.path.join(mv_root, "qa", "verify_multi_song_assets.py")
    uproject = os.path.join(project_root, "VirtualStudio.uproject")
    try:
        proc = subprocess.run(
            [UE_CMD, uproject, "-run=pythonscript", "-script=" + script,
             "-nullrhi", "-unattended", "-nopause"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            universal_newlines=True, timeout=900)
    except Exception as exc:
        return {"ok": False, "fail": None,
                "detail": "UE 启动失败: %s: %s" % (type(exc).__name__, exc)}
    out = proc.stdout or ""
    pattern = os.path.join(
        project_root, "Saved", "MV", "Log", "*", "multi_song_asset_verify.txt")
    candidates = [p for p in glob.glob(pattern) if os.path.getmtime(p) >= run_start - 2.0]
    if not candidates:
        if proc.returncode != 0 or "executed with errors" in out:
            tail = [line for line in out.splitlines() if "Error:" in line][-2:]
            return {"ok": False, "fail": None,
                    "detail": "UE 脚本异常 (exit=%s): %s" % (
                        proc.returncode, " | ".join(tail) or "no error line")}
        return {"ok": False, "fail": None, "detail": "未找到本次运行新写的 UE 校验报告"}
    # 报告优先于退出码：commandlet 的 exit 1 可能来自环境噪音
    # （如 Saved/Config 旧 ini 的 CoreRedirect conflict），而报告 TOTAL 才是校验本体
    report = max(candidates, key=os.path.getmtime)
    with open(report, encoding="utf-8", errors="replace") as f:
        match = TOTAL_RE.search(f.read())
    if not match:
        return {"ok": False, "fail": None, "detail": "UE 报告缺 TOTAL OK/FAIL: %s" % report}
    ok_n, fail_n = int(match.group(1)), int(match.group(2))
    return {"ok": fail_n == 0, "fail": fail_n,
            "detail": "TOTAL OK=%d FAIL=%d (%s)" % (ok_n, fail_n, report)}


def _default_report_path(project_root):
    return mv_log.report_path(
        "song_pipeline_batch_%s.json" % time.strftime("%H%M%S"))


def run_batch(songs, project_root=None, mv_root=None, *, real=False,
              dance_anim=None, report_path=None, checks_path=None, cfg=None):
    """执行批量检查、写报告，返回 0/1。roots 可注入，便于测试不碰真实 Content。"""
    project_root = project_root or _PROJECT
    mv_root = mv_root or _MV
    dance_anim = dance_anim or _dance_anim_from_pipeline(mv_root)
    report_path = report_path or _default_report_path(project_root)
    if cfg is None and checks_path is not None:
        cfg = load_song_checks(checks_path)

    results = []
    sources = []
    for song in songs:
        paths = _song_paths(project_root, mv_root, song)
        sources.extend([paths["sections"], paths["preset"]])
        checks = check_song(song, project_root, mv_root, dance_anim, cfg=cfg)
        for check in checks:
            print("[BATCH] song=%s stage=%s verdict=%s detail=%s" % (
                song, check["stage"], "PASS" if check["ok"] else "FAIL", check["detail"]))
        results.append((song, checks))

    ue = None
    if real:
        ue = _run_ue_verify(project_root, mv_root, time.time())
        print("[BATCH] UE verify ok=%s fail=%s detail=%s" % (
            ue.get("ok"), ue.get("fail"), ue.get("detail")))

    summary = summarize(results, ue=ue, sources=sources)
    from ue.report import write_report
    write_report(report_path, summary["payload"], generator="song_pipeline_batch",
                 verdict=summary["verdict"], counts=summary["counts"],
                 sources=summary["sources"])
    print("[BATCH] report=%s" % report_path)
    print("TOTAL=%s" % summary["verdict"])
    return 0 if summary["verdict"] == "PASS" else 1


def main(argv=None):
    p = argparse.ArgumentParser(description="多歌曲批量 MV 工作流")
    p.add_argument("--list", action="store_true", help="列出从预设发现的歌曲")
    p.add_argument("--songs", default="", help="逗号分隔的歌曲名，默认全部预设")
    p.add_argument("--checks", default="", help="歌曲检查配置 JSON 路径")
    p.add_argument("--real", action="store_true", help="额外运行 UE 多歌曲资产校验")
    p.add_argument("--dry", action="store_true", help="只打印计划，不检查、不写报告")
    args = p.parse_args(argv)

    available = discover_songs(_MV)
    if args.list:
        for song in available:
            print(song)
        return 0

    songs = ([s.strip() for s in args.songs.split(",") if s.strip()]
             if args.songs.strip() else available)
    unknown = [s for s in songs if s not in available]
    if unknown:
        print("[BATCH] 未知歌曲: %s" % ", ".join(unknown), file=sys.stderr)
        return 1

    if args.dry:
        for song in songs:
            print("[BATCH] DRY song=%s stages=%s real=%s" % (
                song, ",".join(STAGES), args.real))
        return 0

    checks_path = (args.checks or os.environ.get("MV_SONG_CHECKS")
                   or DEFAULT_CHECKS_PATH)
    return run_batch(songs, real=args.real, checks_path=checks_path)


if __name__ == "__main__":
    raise SystemExit(main())
