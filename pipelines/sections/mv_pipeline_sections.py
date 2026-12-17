# -*- coding: utf-8 -*-
"""MV 段落编排入口 (S1+S2): 数据驱动地把一首歌拆成 Master + 段落子序列。

复用 mv_common 的 step/finish 约定 (失败不落盘), 报告 MVPipe_Sections_result.txt。
不加载关卡/不生成镜头内容 (那是 S3); 本入口只做"空段落时间轴"骨架。

注意: 不 import mv_pipeline (其模块底部会跑 main())。MV 元信息在此内联一份最小配置,
与 mv_pipeline.CONFIG_MMD 保持一致; S3 接入内容生成时会改用完整 CONFIG_MMD。
"""
import os
import sys
import math

HERE = os.path.dirname(os.path.abspath(__file__))
MV_ROOT = os.path.dirname(os.path.dirname(HERE))
if MV_ROOT not in sys.path:
    sys.path.insert(0, MV_ROOT)

import unreal  # noqa: F401  (仅编辑器内可用)

from mv_common import (env_check, verify_assets, log, step, finish, set_tag,
                       steps_failed, load_asset_safe, record_error)
from mv_sections import (load, validate, frame_table, to_frames,
                         section_length_frames, SectionsError)
from mv_timeline import (build_master, ensure_section_sequence, wire_sections,
                         write_markers, align_master)

# 默认示例数据 (彩虹节拍); 用 --json 可换任意歌曲
# sections.json 归位 workflow/s01_preprod/examples (源数据, UE 只消费编排产物 .uasset)
DEFAULT_JSON = os.path.normpath(os.path.join(MV_ROOT, "workflow", "s01_preprod", "examples", "sections.json"))

# 最小配置: 仅 S1 编排所需字段 (与 mv_pipeline.CONFIG_MMD 一致)
CONFIG = {
    "MV_NAME": "彩虹节拍",
    "CHAR_MESH": "/Game/Characters/NPR/LanRuo/lanruo_Apose",
    "MUSIC": "/Game/MV/Music/彩虹节拍音频",
    "FPS": 30,
}

REQUIRED = ("CHAR_MESH", "MUSIC")
OPTIONAL = ()


@step("build master sequence")
def _master(cfg, audio_len):
    return build_master(cfg, audio_len)


@step("ensure section sequences")
def _ensure_sections(cfg, d):
    frames = {sid: (st, en) for sid, st, en in to_frames(d)}
    for s in d["sections"]:
        st, en = frames[s["id"]]
        ensure_section_sequence(cfg, s, section_length_frames(d, st, en))
    return True


@step("wire sections (subsequence track)")
def _wire(cfg, master, d):
    return wire_sections(cfg, master, d)


@step("write markers")
def _markers(cfg, master, d):
    return write_markers(cfg, master, d)


@step("align master length")
def _align(cfg, master, d, audio_len):
    return align_master(cfg, master, audio_len, d)


def get_audio_len(cfg, fps):
    snd = load_asset_safe(cfg["MUSIC"], "music")
    if not isinstance(snd, unreal.SoundWave):
        raise SectionsError("MUSIC %s is %s, not SoundWave" % (cfg["MUSIC"], snd.get_class().get_name()))
    return int(math.ceil(float(snd.get_editor_property("duration")) * fps))


def main():
    set_tag("MVPipe_Sections")
    min_gb = float(os.environ.get("MV_MIN_COMMIT_GB", "8.0"))
    if not env_check(min_avail_commit_gb=min_gb):
        # 中止也要留 FAIL 报告: 空 RESULTS 的 finish() 会把中止写成 PASS
        record_error(RuntimeError("env_check: 可用提交内存不足 %.1f GB" % min_gb))
        finish()
        raise SystemExit(2)

    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=DEFAULT_JSON, help="path to sections.json")
    ap.add_argument("--dry", action="store_true", help="校验+建资产但不保存")
    ns = ap.parse_args()

    cfg = dict(CONFIG)
    d = load(ns.json)
    errs = validate(d)
    if errs:
        log("VALIDATION FAILED")
        for e in errs:
            log("  - " + e)
        # 校验失败也要落 FAIL 报告, 不能让空 RESULTS 的 finish() 冒充 PASS
        record_error(RuntimeError("sections.json 校验失败: %s" % "; ".join(errs)))
        finish()
        raise SystemExit(1)
    cfg["FPS"] = int(d["fps"])
    log("=" * 60)
    log("MV sections pipeline: %s | %d section(s)" % (d["song"], len(d["sections"])))
    log(frame_table(d))

    audio_len = get_audio_len(cfg, cfg["FPS"])
    log("audio length = %d frames (@%d fps)" % (audio_len, cfg["FPS"]))

    verify_assets(cfg, REQUIRED, OPTIONAL)
    if steps_failed():
        return finish()

    master = _master(cfg, audio_len)
    if steps_failed():
        return finish()
    _ensure_sections(cfg, d)
    if steps_failed():
        return finish()
    _wire(cfg, master, d)
    if steps_failed():
        return finish()
    _markers(cfg, master, d)
    if steps_failed():
        return finish()
    _align(cfg, master, d, audio_len)
    if steps_failed():
        return finish()

    if ns.dry:
        log("DRY run: skip save_asset")
    else:
        # S1 不加载关卡, 跳过 mv_common.save_all 里的 save_level(); 只保存新资产 + 脏包
        try:
            unreal.EditorAssetLibrary.save_asset(cfg["MASTER_SEQ"], only_if_is_dirty=False)
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
            log("saved master + %d section sequences" % len(d["sections"]))
        except Exception as e:
            log("WARN: save failed (%s); 资产可能已创建但未落盘" % e)
    ok = finish()
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
