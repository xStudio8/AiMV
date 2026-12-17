# -*- coding: utf-8 -*-
"""配置驱动检查器：校验每首歌在 Scripts/MV/config/<song_id>/ 的全阶段配置
完整性与 schema，s01–s12 逐阶段对照各阶段校验器的真实消费字段。

模块功能：
  1. 完整性：STAGE_CONFIG_FILES 11 件套逐项存在性检查；
  2. schema 抽检：按各阶段校验器实际消费的字段名核对（proc_config 的
     scatters/budget、fx_config 的 slot/demand、camera_lock 的 locked/dirty 等）；
  3. 结果落 Saved/MV/Log/<日期>/qa/stage_configs_check_result.txt，FAIL 即退出码 1。

用法:
  python tools/check_stage_configs.py                # 全部歌曲
  python tools/check_stage_configs.py --song <id>    # 单首歌
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contract.paths import STAGE_CONFIG_FILES, song_config_dir  # noqa: E402

MV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_ROOT = os.path.join(MV, "config")

PASS = "PASS"
FAIL = "FAIL"
WARN = "WARN"


def _check(desc, ok, detail=""):
    return {"stage": desc, "verdict": PASS if ok else FAIL, "detail": detail}


def check_schema(key, data):
    """按各阶段校验器真实消费的字段做 schema 抽检，返回问题列表。"""
    errs = []
    if key == "suno_style":
        for f in ("song_id", "title", "bpm", "duration_sec", "fps"):
            if f not in data:
                errs.append("缺字段 %s" % f)
        bpm = data.get("bpm")
        if isinstance(bpm, bool) or not isinstance(bpm, int) or bpm <= 0:
            errs.append("bpm 须为正整数")
        for ly in (data.get("lyrics") or []):
            if "t" not in ly or "line" not in ly:
                errs.append("lyrics 项缺 t/line")
                break
    elif key == "character_pack":
        if not isinstance(data.get("locked"), bool):
            errs.append("locked 须为 bool")
        for ch in (data.get("characters") or []):
            if not ch.get("id") or not ch.get("meta_human"):
                errs.append("characters 项缺 id/meta_human")
                break
    elif key == "proc_config":
        # 与 s06 proc_gen.validate_scatter 的消费 schema 对齐（审计 P1）
        if "scatters" not in data:
            errs.append("缺 scatters 字段（现存为 %s，校验器只认 scatters/budget）"
                        % (list(data.keys())[:5]))
        else:
            for sc in (data.get("scatters") or []):
                if not sc.get("count", 0) > 0:
                    errs.append("scatters 项 count 须 >0")
                    break
                if "seed" not in sc:
                    errs.append("scatters 项缺 seed")
                    break
            if data.get("budget") is not None and data.get("budget") <= 0:
                errs.append("budget 须 >0")
    elif key == "fx_config":
        slots = [fx.get("slot") for fx in (data.get("fx") or [])]
        # 先收集完全部 slot 再判空/判重，避免 break 短路漏检
        if any(not s for s in slots):
            errs.append("fx 存在空 slot")
        else:
            dups = sorted({s for s in slots if slots.count(s) > 1})
            if dups:
                errs.append("slot 重复: %s" % dups)
    elif key == "lighting_config":
        for f in ("preset", "directional_light", "sky_light", "fog"):
            if f not in data:
                errs.append("缺字段 %s" % f)
    elif key == "camera_lock":
        if not isinstance(data.get("locked"), bool):
            errs.append("locked 须为 bool")
        if not isinstance(data.get("shots"), list):
            errs.append("shots 须为数组")
    elif key == "color_grade":
        if "mood_ref" not in data:
            errs.append("缺 mood_ref")
    elif key == "pp_settings":
        if "mood_ref" not in data:
            errs.append("缺 mood_ref")
        for f in ("bloom", "dof"):
            if f in data and not isinstance(data[f], dict):
                errs.append("%s 须为对象" % f)
    elif key in ("rig_report", "anim_seq", "layout"):
        if not data:
            errs.append("空配置（死配置：无管线消费方，见阶段审计）")
    return errs


def check_song(song_id):
    """返回 (rows, has_fail)。rows: [stage, verdict, detail]。"""
    rows = []
    d = song_config_dir(song_id)
    has_fail = False
    if not os.path.isdir(d):
        rows.append(("*", FAIL, "歌曲配置目录不存在: %s" % d))
        return rows, True
    for key in STAGE_CONFIG_FILES:
        p = os.path.join(d, key + ".json")
        if not os.path.isfile(p):
            rows.append((key, FAIL, "缺 %s.json" % key))
            has_fail = True
            continue
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            rows.append((key, FAIL, "JSON 解析失败: %s" % e))
            has_fail = True
            continue
        errs = check_schema(key, data)
        if errs:
            rows.append((key, FAIL, "; ".join(errs)))
            has_fail = True
        else:
            rows.append((key, PASS, "ok"))
    return rows, has_fail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", default=None, help="只查指定歌曲")
    args = ap.parse_args()

    if args.song:
        songs = [args.song]
    else:
        songs = sorted(d for d in os.listdir(CONFIG_ROOT)
                       if d != "character_presets"
                       and os.path.isdir(os.path.join(CONFIG_ROOT, d)))

    all_rows = []
    any_fail = False
    for song in songs:
        rows, has_fail = check_song(song)
        any_fail = any_fail or has_fail
        all_rows.append("== %s: %s" % (
            song, "FAIL" if has_fail else "PASS"))
        for key, verdict, detail in rows:
            all_rows.append("  [%s] %-16s %s" % (verdict, key, detail))
        all_rows.append("")

    summary = "TOTAL songs=%d FAIL=%d" % (
        len(songs), sum(1 for r in all_rows if r.startswith("== ") and "FAIL" in r))
    all_rows.append(summary)
    print("\n".join(all_rows))

    try:
        import mv_log
        mv_log.write_text("stage_configs_check_result.txt", all_rows, stage="qa")
    except Exception as e:
        print("[WARN] 报告落盘失败（不影响退出码）: %r" % e)
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
