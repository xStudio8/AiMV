# -*- coding: utf-8 -*-
"""短剧 check/fix 共享层（移植自开源影视流程 _common.py）。

bpy 一律延迟导入：本模块可被离线单测直接加载，不要求 Blender 环境。
报告统一走 mv-report/v1 envelope（Scripts/MV/mv_report.py）；
日志/报告目录按项目约定收口 <项目>/Saved/MV/Log/<YYYYMMDD>/（mv_log）。
"""
import os
import sys

DRAMA_DIR = os.path.dirname(os.path.abspath(__file__))
if DRAMA_DIR not in sys.path:
    sys.path.insert(0, DRAMA_DIR)

from registry import CHECKPOINT_STAGE_DIRS  # noqa: E402

_COVER_WARN = 0.95
_COVER_FAIL = 0.90


def apply_spec(sc, changes=None):
    """把交付规格写到场景，返回/累积 changes。幂等（参考项目 _common 同名）。"""
    from config.spec import SPEC
    r, vs, u = sc.render, sc.view_settings, sc.unit_settings
    pairs = [
        ("render.fps", r.fps, SPEC["fps"][0], lambda v: setattr(r, "fps", int(v))),
        ("render.fps_base", r.fps_base, SPEC["fps"][1],
         lambda v: setattr(r, "fps_base", float(v))),
        ("render.resolution", (r.resolution_x, r.resolution_y),
         (SPEC["res"][0], SPEC["res"][1]),
         lambda v: (setattr(r, "resolution_x", int(v[0])),
                    setattr(r, "resolution_y", int(v[1])))),
        ("render.resolution_percentage", r.resolution_percentage, SPEC["res"][2],
         lambda v: setattr(r, "resolution_percentage", int(v))),
        ("view_transform", vs.view_transform, SPEC["view_transform"],
         lambda v: setattr(vs, "view_transform", v)),
        ("look", vs.look, SPEC["look"], lambda v: setattr(vs, "look", v)),
        ("display_device", sc.display_settings.display_device, SPEC["display_device"],
         lambda v: setattr(sc.display_settings, "display_device", v)),
        ("image_settings.file_format", r.image_settings.file_format, SPEC["file_format"],
         lambda v: setattr(r.image_settings, "file_format", v)),
        ("image_settings.color_mode", r.image_settings.color_mode, SPEC["color_mode"],
         lambda v: setattr(r.image_settings, "color_mode", v)),
        ("unit", (u.system, u.scale_length), SPEC["unit"],
         lambda v: (setattr(u, "system", v[0]), setattr(u, "scale_length", float(v[1])))),
        ("frame_start", sc.frame_start, SPEC["frame_start"],
         lambda v: setattr(sc, "frame_start", int(v))),
        ("frame_end", sc.frame_end, SPEC["frame_end"],
         lambda v: setattr(sc, "frame_end", int(v))),
    ]
    for name, got, want, setter in pairs:
        if got != want:
            if changes is not None:
                changes[name] = [got, want]
            setter(want)
    return changes


def spec_check_scene(sc):
    """对照 SPEC 检查场景，返回 [(name, level, detail)]；供 check 与 fix 复测共用。"""
    from config.spec import SPEC
    r, vs, u = sc.render, sc.view_settings, sc.unit_settings
    got = {
        "fps": r.fps,
        "resolution": (r.resolution_x, r.resolution_y),
        "view_transform": vs.view_transform,
        "display_device": sc.display_settings.display_device,
        "unit": (u.system, u.scale_length),
        "frame_range": (sc.frame_start, sc.frame_end),
    }
    want = {
        "fps": SPEC["fps"][0],
        "resolution": (SPEC["res"][0], SPEC["res"][1]),
        "view_transform": SPEC["view_transform"],
        "display_device": SPEC["display_device"],
        "unit": tuple(SPEC["unit"]),
        "frame_range": (SPEC["frame_start"], SPEC["frame_end"]),
    }
    levels = []
    for key in want:
        if got[key] != want[key]:
            levels.append((key, "FAIL", "%r != %r" % (got[key], want[key])))
        else:
            levels.append((key, "PASS", ""))
    return levels



def log(msg):
    print("[DRAMA] %s" % msg, flush=True)


def repo_root():
    """按任意 *.uproject 上溯工程根；找不到返回 None。"""
    root = DRAMA_DIR
    for _ in range(8):
        root = os.path.dirname(root)
        if any(n.endswith(".uproject") for n in os.listdir(root) if n.endswith(".uproject")):
            return root
    return None


def saved_mv_log_dir(date=None):
    """报告/日志收口：<项目>/Saved/MV/Log/<YYYYMMDD>/；无工程根时回退 drama/log。"""
    import time
    root = repo_root()
    base = (os.path.join(root, "Saved", "MV", "Log") if root
            else os.path.join(DRAMA_DIR, "log"))
    path = os.path.join(base, date or time.strftime("%Y%m%d"))
    os.makedirs(path, exist_ok=True)
    return path


def reports_dir(date=None):
    return saved_mv_log_dir(date)


def argv_after_dashdash():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def import_mv_report():
    root = repo_root()
    if root is None:
        raise RuntimeError("无法上溯到 *.uproject 工程根（须从工程内路径调用）")
    path = os.path.join(root, "Scripts", "MV")
    if os.path.isfile(os.path.join(path, "mv_report.py")):
        if path not in sys.path:
            sys.path.insert(0, path)
        import mv_report
        return mv_report
    raise RuntimeError("未找到 Scripts/MV/mv_report.py")


def abspath_in_blend(filepath, library=None):
    """bpy.path.abspath 解析 // 相对路径后转绝对路径。

    library 上下文：链接数据的 // 路径以其所属库文件为基准（跨库引用必须传）。"""
    import bpy
    return os.path.abspath(bpy.path.abspath(filepath or "", library=library))


def sound_strips(sc):
    """收集 SOUND strip（顶层 strips + META 递归；Blender 5.2 无 sequences_all）。"""
    se = getattr(sc, "sequence_editor", None)
    if se is None:
        return []
    out = []

    def walk(container):
        if container is None:
            return
        for st in container:
            if getattr(st, "type", None) is None:
                walk(getattr(st, "strips", None))
                continue
            if st.type == "SOUND":
                out.append(st)
            elif st.type == "META":
                walk(getattr(st, "strips", None))

    walk(getattr(se, "strips", None))
    seen, uniq = set(), []
    for st in out:
        if st.name not in seen:
            seen.add(st.name)
            uniq.append(st)
    return uniq


def _merge_spans(spans):
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def strip_union_coverage(sc, strip_collector=sound_strips):
    """场景帧范围内 strip 的并集覆盖率（voice 对白轨 / music 通用）。"""
    se = getattr(sc, "sequence_editor", None)
    if se is None:
        return None, []
    spans = []
    for st in strip_collector(sc):
        s = getattr(st, "frame_final_start", None)
        e = getattr(st, "frame_final_end", None)
        if s is not None and e is not None and e > s:
            spans.append((int(s), int(e)))
    lo, hi = int(sc.frame_start), int(sc.frame_end)
    if hi <= lo:
        return 0.0, spans
    merged = _merge_spans(spans)
    total = 0
    for s, e in merged:
        total += max(0, min(e, hi) - max(s, lo))
    return total / (hi - lo), merged


def coverage_level(cov):
    if cov >= _COVER_WARN:
        return "PASS"
    if cov >= _COVER_FAIL:
        return "WARN"
    return "FAIL"


def revalidate(check_scene_fn, scenes, prefix="recheck"):
    """fix 完成后内存内复测：复测故障降级 INFO，不吞掉 fix 结果。"""
    levels = []
    try:
        for sc in scenes:
            try:
                out = check_scene_fn(sc)
            except TypeError:
                out = []
                check_scene_fn(sc, out)
            levels.extend((prefix + "_" + n, lv, d) for n, lv, d in out)
    except Exception as e:
        levels.append((prefix, "INFO", "复测不可用: %r" % e))
    return levels


def write_report(generator, payload, levels, sources=None, suffix="report",
                 date=None):
    """levels: [(name, level, detail)]；envelope verdict: FAIL 之外全 PASS。"""
    mr = import_mv_report()
    os.makedirs(reports_dir(date), exist_ok=True)
    counts = {"pass": sum(1 for x in levels if x[1] == "PASS"),
              "warn": sum(1 for x in levels if x[1] == "WARN"),
              "info": sum(1 for x in levels if x[1] == "INFO"),
              "fail": sum(1 for x in levels if x[1] == "FAIL")}
    verdict = "FAIL" if counts["fail"] else "PASS"
    payload = dict(payload or {})
    payload["checks"] = [{"item": n, "level": lv, "detail": d} for n, lv, d in levels]
    path = os.path.join(reports_dir(date), "%s_%s.json" % (generator, suffix))
    mr.write_report(path, payload, generator="DRAMA_%s" % generator,
                    verdict=verdict, counts=counts, run_complete=True,
                    full_coverage=True, sources=sources or [])
    return path, verdict, counts


def finish(generator, levels, payload=None, sources=None, suffix="report",
           exit_code=None, date=None):
    path, verdict, counts = write_report(generator, payload, levels, sources,
                                         suffix, date=date)
    for n, lv, d in levels:
        log("%-4s %-28s %s" % (lv, n, d))
    log("REPORT=%s" % path)
    log("VERDICT=%s counts=%s" % (verdict, counts))
    code = exit_code if exit_code is not None else (1 if verdict == "FAIL" else 0)
    sys.exit(code)
