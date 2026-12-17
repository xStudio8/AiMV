# -*- coding: utf-8 -*-
"""MV 资产匹配打分（song_analysis.json + mv_library.csv → selection.json）。

对应 Docs/AI动画工作流-UE.md 第四部分：按统一标签词表打分，为角色/舞台/舞蹈/
镜头/特效/PP/灯光生成选型与时间轴计划（小节号）。纯 Python，不 import unreal；
资产目录契约来自 Scripts/MV/contract/mv_library_contract.py，日志走 mv_log.py。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys

_MV_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

# 契约模块按文件路径加载：unittest discover 等场景会预导入 tests/contract 空包，
# 包名解析会被遮蔽（Tests 目录下存在同名包），文件路径导入则完全免疫
_spec = importlib.util.spec_from_file_location(
    "mv_library_contract",
    os.path.join(_MV_ROOT, "contract", "mv_library_contract.py"))
contract = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = contract
_spec.loader.exec_module(contract)
from pipelines.song.mv_song_analysis import validate_song_analysis  # noqa: E402
from mv_log import write_report  # noqa: E402
from contract.match_policy import load_policy  # noqa: E402

_POLICY = load_policy()
PLAY_RATE_MIN = _POLICY["hard_filters"]["play_rate_min"]
PLAY_RATE_MAX = _POLICY["hard_filters"]["play_rate_max"]


def _camera_rules(policy):
    """从全局策略生成镜头规则：<段落tag> -> (间隔小节列表, 机位序列)。"""
    camera = policy["rules"]["camera"]
    rules = {}
    for tag, item in camera.get("sections", {}).items():
        rules[tag] = (tuple(item["sizes"]), item.get("cams") or None)
    return rules


CAMERA_RULES = _camera_rules(_POLICY)
CAMERA_POOL = list(_POLICY["rules"]["camera"]["pool"])


# ---------------------------------------------------------------- 打分基础

import mv_match  # noqa: E402  唯一打分/选择实现（策略驱动）


def _hits(tags, dim, values, policy=None):
    """统一命中打分：归一标签 + 策略权重，复用 mv_match.hit_score。"""
    return mv_match.hit_score(tags, dim, values, policy=policy)


def _best_play_rate(song_bpm, native_bpm, policy=None):
    """舞蹈节拍倍率：r=song_bpm/native_bpm，候选 [r, r/2, r*2] 取最接近 1.0 者；
    不在策略声明的 play_rate 区间内返回 None（淘汰）。"""
    resolved = policy or _POLICY
    rate_min = resolved["hard_filters"]["play_rate_min"]
    rate_max = resolved["hard_filters"]["play_rate_max"]
    if not native_bpm or native_bpm <= 0:
        return None
    ratio = song_bpm / native_bpm
    play_rate = min((ratio, ratio / 2, ratio * 2), key=lambda c: abs(c - 1.0))
    if rate_min <= play_rate <= rate_max:
        return round(play_rate, 4)
    return None


def _energy_scale(policy):
    tiers = policy["rules"]["light"]["energy_tiers"].values()
    return max((item.get("energy", 0) for item in tiers), default=0) or 1


def _energy_allowed(section, policy):
    """段落能量（按策略灯光的能量上限归一）低于 hard_filters.energy_min 时淘汰。"""
    return section.get("energy", 0) / _energy_scale(policy) >= policy["hard_filters"]["energy_min"]


def _chunks(start_bar, end_bar, sizes):
    """把 [start_bar, end_bar] 按 sizes 循环切分，余量 >=1 小节时单独成镜。

    尾段余量小于当前 size 时钳制为余量本身，因此"交替"只在完整周期内成立
    （如 sizes=[4,2] 剩 5 小节会切成 [4,1]）；跨段后 i 重置、重新从 sizes[0] 开始。
    """
    chunks = []
    cur = start_bar
    i = 0
    while cur <= end_bar:
        size = sizes[i % len(sizes)]
        if end_bar - cur + 1 < size:
            size = end_bar - cur + 1  # 尾段合并，不留空窗
        chunks.append((cur, cur + size - 1))
        cur += size
        i += 1
    return chunks


# ---------------------------------------------------------------- 分类选型

def _pick_character(song, rows, policy=None, trace=None):
    """角色：硬性 gender 与主唱一致；genre/mood 使用全局策略权重，零分回退默认角色。"""
    resolved = policy or _POLICY
    style = song["style"]
    vocal = (style.get("vocal") or "").casefold()
    required_gender = None
    for gender in resolved["hard_filters"]["vocal"]:
        if gender.casefold() in vocal:
            required_gender = gender.casefold()
            break
    song_moods = set(style.get("mood", []))

    best, best_score, fallback = None, None, False
    cands = []
    for row in rows:
        if row["category"] != "character":
            continue
        tags = row["tags"]
        if required_gender and tags.get("gender") != required_gender:
            continue
        score = _hits(tags, "genre", {style.get("genre", "")}, resolved)
        score += _hits(tags, "mood", song_moods, resolved)
        cands.append((score, row["asset_id"], row))
    if cands:
        cands.sort(key=lambda item: (-item[0], item[1]))
        best, best_score = cands[0][2], cands[0][0]
    if best_score == 0:
        default_row = next((row for row in rows
                            if row["category"] == "character"
                            and row.get("path") == resolved["defaults"]["character"]), None)
        if default_row is not None:
            best, fallback = default_row, True
    if trace is not None:
        trace.append({"field": "character", "chosen": best["asset_id"] if best else None,
                      "score": best_score, "fallback": fallback,
                      "weights": {"genre": resolved["weights"]["genre"],
                                  "mood": resolved["weights"]["mood"]}})
    return best, best_score


def _pick_stage(song, rows, policy=None, trace=None):
    """舞台：genre/mood 使用全局策略权重，零分回退默认舞台。"""
    resolved = policy or _POLICY
    style = song["style"]
    song_moods = set(style.get("mood", []))
    best, best_score, fallback = None, None, False
    cands = []
    for row in rows:
        if row["category"] != "stage":
            continue
        tags = row["tags"]
        score = _hits(tags, "genre", {style.get("genre", "")}, resolved)
        score += _hits(tags, "mood", song_moods, resolved)
        cands.append((score, row["asset_id"], row))
    if cands:
        cands.sort(key=lambda item: (-item[0], item[1]))
        best, best_score = cands[0][2], cands[0][0]
    if best_score == 0:
        default_row = next((row for row in rows
                            if row["category"] == "stage"
                            and row.get("path") == resolved["defaults"]["stage_level"]), None)
        if default_row is not None:
            best, fallback = default_row, True
    if trace is not None:
        trace.append({"field": "stage", "chosen": best["asset_id"] if best else None,
                      "score": best_score, "fallback": fallback,
                      "weights": {"genre": resolved["weights"]["genre"],
                                  "mood": resolved["weights"]["mood"]}})
    return best, best_score


def _pick_dances(song, rows, policy=None, trace=None):
    """舞蹈：节拍倍率与段落能量硬淘汰；energy 差值 + genre 命中用策略权重；
    最近 4 段不重复，过滤后无候选才允许重复（避免段落空窗）。"""
    resolved = policy or _POLICY
    weights = resolved["weights"]
    song_bpm = song["bpm"]
    dances = [r for r in rows if r["category"] == "dance"]
    plans = []
    recent = []  # 含当前段在内的最近 4 段用过的 asset_id
    empty = 0
    for sec in song["sections"]:
        candidates = []
        if _energy_allowed(sec, resolved):
            for row in dances:
                play_rate = _best_play_rate(song_bpm, row.get("native_bpm"), resolved)
                if play_rate is None:
                    continue
                tags = row["tags"]
                energy = tags.get("energy")
                diff = abs(energy - sec["energy"]) if isinstance(
                    energy, (int, float)) and not isinstance(energy, bool) else 3
                score = -weights["energy"] * diff
                score += _hits(tags, "genre", {song["style"].get("genre", "")}, resolved)
                candidates.append((score, row, play_rate))
        fresh = [c for c in candidates if c[1]["asset_id"] not in recent]
        pool = fresh or candidates
        if not pool:
            plans.append((sec, None, None))
            empty += 1
            continue
        pool.sort(key=lambda c: (-c[0], c[1]["asset_id"]))
        _score, row, play_rate = pool[0]
        plans.append((sec, row, play_rate))
        recent.append(row["asset_id"])
        recent = recent[-4:]
    if trace is not None:
        trace.append({"field": "dance", "planned": len(plans) - empty, "empty": empty,
                      "weights": {"energy": weights["energy"], "genre": weights["genre"]}})
    return plans


def _pick_fx(song, rows, policy=None, trace=None):
    """特效：策略能量容差硬过滤 + section/mood 加权；每段最多 max_per_section 个。"""
    resolved = policy or _POLICY
    fx_rule = resolved["rules"]["fx"]
    tolerance = fx_rule["energy_tolerance"]
    song_moods = set(song["style"].get("mood", []))
    fx_rows = [r for r in rows if r["category"] == "fx"]
    plan = []
    for sec in song["sections"]:
        scored = []
        if _energy_allowed(sec, resolved):
            for row in fx_rows:
                tags = row["tags"]
                energy = tags.get("energy")
                if not isinstance(energy, (int, float)) or energy < sec["energy"] - tolerance:
                    continue
                score = _hits(tags, "section", {sec["tag"]}, resolved)
                score += _hits(tags, "mood", song_moods, resolved)
                scored.append((score, row))
        scored.sort(key=lambda c: (-c[0], c[1]["asset_id"]))
        plan.append((sec, [(row, score) for score, row in scored[:fx_rule["max_per_section"]]
                           if score > 0]))
    if trace is not None:
        trace.append({"field": "fx", "selected": sum(len(picks) for _sec, picks in plan),
                      "weights": {"section": resolved["weights"]["section"],
                                  "mood": resolved["weights"]["mood"]}})
    return plan


def _pick_pp(song, rows, policy=None, trace=None):
    """PP：mood 使用策略权重；Chorus / Bridge 优先换和上一段不同的预设。"""
    resolved = policy or _POLICY
    song_moods = set(song["style"].get("mood", []))
    pp_rows = [r for r in rows if r["category"] == "pp"]
    plan = []
    previous = None
    for sec in song["sections"]:
        scored = []
        for row in pp_rows:
            score = _hits(row["tags"], "mood", song_moods, resolved)
            if sec["tag"] in ("Chorus", "Bridge") and row["asset_id"] == previous:
                score -= 5  # 高潮段优先换不同的
            scored.append((score, row))
        scored.sort(key=lambda c: (-c[0], c[1]["asset_id"]))
        if not scored:
            raise ValueError("资产库中没有 pp 资产（category=pp 为空）")
        score, row = scored[0]
        plan.append((sec, row))
        previous = row["asset_id"]
    if trace is not None:
        trace.append({"field": "pp", "selected": len(plan),
                      "weights": {"mood": resolved["weights"]["mood"]}})
    return plan


def _pick_lights(song, rows, policy=None, trace=None):
    """灯光：段落按策略映射到 energy tier，再以 energy 差值 + mood 加权。"""
    resolved = policy or _POLICY
    weights = resolved["weights"]
    light_rule = resolved["rules"]["light"]
    song_moods = set(song["style"].get("mood", []))
    light_rows = [r for r in rows if r["category"] == "light"]
    plan = []
    for sec in song["sections"]:
        tier_name = light_rule["sections"].get(sec["tag"])
        tier = light_rule["energy_tiers"].get(tier_name) or {}
        target_energy = tier.get("energy", sec["energy"])
        moods = set(tier.get("moods") or song_moods)
        scored = []
        for row in light_rows:
            energy = row["tags"].get("energy")
            diff = abs(energy - target_energy) if isinstance(
                energy, (int, float)) and not isinstance(energy, bool) else 3
            score = -weights["energy"] * diff
            score += _hits(row["tags"], "mood", moods, resolved)
            scored.append((score, row))
        scored.sort(key=lambda c: (-c[0], c[1]["asset_id"]))
        if not scored:
            raise ValueError("资产库中没有 light 资产（category=light 为空）")
        plan.append((sec, scored[0][1]))
    if trace is not None:
        trace.append({"field": "light", "selected": len(plan),
                      "weights": {"energy": weights["energy"], "mood": weights["mood"]}})
    return plan


def _pick_shots(song, policy=None, trace=None):
    """镜头按策略 CAMERA_RULES 切换；Bridge 选未用机位，未知段落走 fallback。"""
    resolved = policy or _POLICY
    rules = _camera_rules(resolved)
    pool = list(resolved["rules"]["camera"]["pool"])
    fallback = resolved["rules"]["camera"].get("fallback")
    fallback_rule = (tuple(fallback["sizes"]), list(fallback["cams"])) if fallback \
        else rules["Verse"]
    verse_rule = rules.get("Verse", fallback_rule)
    shots = []
    used_cams = set()
    bridge_used = set()
    verse_i = 0
    chorus_i = 0
    for sec in song["sections"]:
        tag = sec["tag"]
        if tag == "Bridge":
            sizes = rules.get("Bridge", ([2], None))[0]
            for start, end in _chunks(sec["start_bar"], sec["end_bar"], sizes):
                fresh = [cam for cam in pool if cam not in used_cams]
                cam = fresh[0] if fresh else pool[len(bridge_used) % len(pool)]
                bridge_used.add(cam)
                used_cams.add(cam)
                shots.append({"cam_tag": cam, "start_bar": start, "end_bar": end})
            continue
        if tag in ("Chorus", "Drop"):
            sizes, cams = rules.get("Chorus", rules.get("Drop", verse_rule))
            cams = cams or pool
            for start, end in _chunks(sec["start_bar"], sec["end_bar"], sizes):
                cam = cams[chorus_i % len(cams)]
                chorus_i += 1
                used_cams.add(cam)
                shots.append({"cam_tag": cam, "start_bar": start, "end_bar": end})
            continue
        if tag in rules:
            sizes, cams = rules[tag]
            cams = cams or pool
            step = 0
            for start, end in _chunks(sec["start_bar"], sec["end_bar"], sizes):
                cam = cams[step % len(cams)]
                step += 1
                used_cams.add(cam)
                shots.append({"cam_tag": cam, "start_bar": start, "end_bar": end})
        else:
            sizes, cams = fallback_rule
            for start, end in _chunks(sec["start_bar"], sec["end_bar"], sizes):
                cam = cams[verse_i % len(cams)]
                verse_i += 1
                used_cams.add(cam)
                shots.append({"cam_tag": cam, "start_bar": start, "end_bar": end})
    if trace is not None:
        trace.append({"field": "shot", "shots": len(shots),
                      "cams": sorted(used_cams)})
    return shots


# ---------------------------------------------------------------- 主入口

def build_selection(song, rows, policy=None):
    """打分并组装 selection.json 结构；返回 (selection, notes)。

    selection 键集合保持不变；trace 只写 notes/旁车报告，避免污染消费方 schema。
    """
    resolved = policy or _POLICY
    errors = validate_song_analysis(song)
    # wav_path 仅装配阶段需要，匹配打分不依赖，降级为警告：
    # "缺少必填字段: wav_path"（缺键）与 "wav_path 必须是非空字符串"（空值）都放行
    errors = [e for e in errors
              if not (e.startswith("wav_path") or e.endswith(": wav_path"))]
    if errors:
        raise ValueError("song_analysis 校验失败: " + "; ".join(errors))

    notes = []
    trace = []
    char, char_score = _pick_character(song, rows, resolved, trace)
    if char is None:
        raise ValueError("没有满足 gender 硬性条件的角色资产")
    if char_score == 0:
        notes.append("角色 %s 打分 0（genre/mood 零命中，按策略默认项/字典序兜底），建议补库或人工复核"
                     % char["asset_id"])
    stage, stage_score = _pick_stage(song, rows, resolved, trace)
    if stage is None:
        raise ValueError("资产库中没有舞台资产")
    if stage_score == 0:
        notes.append("舞台 %s 打分 0（genre/mood 零命中，按策略默认项/字典序兜底），建议补库或人工复核"
                     % stage["asset_id"])

    dance_plan = []
    for sec, row, play_rate in _pick_dances(song, rows, resolved, trace):
        if row is None:
            notes.append(f"[{sec['tag']}] 没有可用舞蹈（节拍倍率/能量门槛全部越界）")
            continue
        dance_plan.append({"anim": row["path"], "start_bar": sec["start_bar"],
                           "end_bar": sec["end_bar"], "play_rate": play_rate})

    fx_plan = []
    for sec, picks in _pick_fx(song, rows, resolved, trace):
        for row, _score in picks:
            fx_plan.append({"preset": row["path"],
                            "start_bar": sec["start_bar"], "end_bar": sec["end_bar"]})

    pp_plan = [{"preset": row["path"], "start_bar": sec["start_bar"],
                "end_bar": sec["end_bar"]}
               for sec, row in _pick_pp(song, rows, resolved, trace)]
    light_plan = [{"preset": row["path"], "start_bar": sec["start_bar"],
                   "end_bar": sec["end_bar"]}
                  for sec, row in _pick_lights(song, rows, resolved, trace)]
    shots = _pick_shots(song, resolved, trace)

    selection = {
        "id": song["id"],
        "character": char["path"],
        "stage_level": stage["path"],
        "dance_plan": dance_plan,
        "shot_plan": shots,
        "fx_plan": fx_plan,
        "pp_plan": pp_plan,
        "light_plan": light_plan,
    }
    notes.append(f"character={char['asset_id']} score={char_score} "
                 f"stage={stage['asset_id']} score={stage_score}")
    if resolved["trace"]:
        weights = resolved["weights"]
        notes.append("trace schema=%s weights=genre:%s,mood:%s,energy:%s,section:%s"
                     % (resolved["schema"], weights["genre"], weights["mood"],
                        weights["energy"], weights["section"]))
        for item in trace:
            notes.append("trace %s chosen=%s score=%s fallback=%s"
                         % (item["field"], item.get("chosen"), item.get("score"),
                            bool(item.get("fallback"))))
    return selection, notes


def _selftest():
    """内嵌自检：内联 CSV + 最小 song_analysis 验证打分与倍率淘汰。"""
    import tempfile
    tmp = tempfile.mkdtemp(prefix="mv_match_selftest_")
    tag_csv = os.path.join(tmp, "tags.csv")
    lib_csv = os.path.join(tmp, "lib.csv")
    with open(tag_csv, "w", encoding="utf-8", newline="") as fh:
        fh.write("dimension,value\n"
                 "gender,female\ngender,male\n"
                 "genre,synthwave\ngenre,edm\n"
                 "mood,night\nmood,aggressive\nmood,dreamy\n"
                 "energy,1\nenergy,2\nenergy,3\nenergy,4\nenergy,5\n"
                 "section,Chorus\nsection,Drop\n"
                 "shot_type,closeup\nshot_type,orbit\n")
    with open(lib_csv, "w", encoding="utf-8", newline="") as fh:
        fh.write("asset_id,category,path,tags,native_bpm,beats_length,loopable,duration_sec,notes\n")
        fh.write("CHAR_F,character,/Game/C/F,gender:female;genre:synthwave,,,False,0,\n")
        fh.write("CHAR_M,character,/Game/C/M,gender:male;genre:edm,,,False,0,\n")
        fh.write("STAGE_N,stage,/Game/S/N,genre:synthwave;mood:night,,,False,0,\n")
        fh.write("DANCE_OK,dance,/Game/D/OK,genre:synthwave;energy:3,120,16,True,30,\n")
        fh.write("DANCE_BAD,dance,/Game/D/BAD,genre:synthwave;energy:3,170,16,True,30,\n")
        fh.write("FX_SPARK,fx,/Game/F/S,energy:5;mood:aggressive;section:Drop,,,True,8,\n")
        fh.write("PP_NIGHT,pp,/Game/P/N,mood:night,,,True,4,\n")
        fh.write("PP_DREAM,pp,/Game/P/D,mood:dreamy,,,True,4,\n")
        fh.write("LIGHT_W,light,/Game/L/W,mood:night;energy:2,,,True,4,\n")

    rows = contract.load_library(lib_csv)
    assert not contract.validate_library(rows, contract.load_tag_dictionary(tag_csv))
    assert rows[0]["tags"]["gender"] == "female"  # tags 解析成功

    song = {
        "id": "T1", "wav_path": "D:/MV/T1.wav", "bpm": 120,
        "first_downbeat_sec": 0.5, "beats_per_bar": 4,
        "style": {"genre": "synthwave", "mood": ["night"], "vocal": "female",
                  "instruments": []},
        "sections": [
            {"tag": "Intro", "start_bar": 1, "end_bar": 4, "energy": 1, "mood": ""},
            {"tag": "Chorus", "start_bar": 5, "end_bar": 12, "energy": 4, "mood": ""},
        ],
    }
    selection, _notes = build_selection(song, rows)

    # 角色硬性 gender：vocal=female 必须选中 CHAR_F
    assert selection["character"] == "/Game/C/F", selection["character"]
    assert selection["stage_level"] == "/Game/S/N"
    # 倍率：bpm120/native120 -> r=1.0 倍速 OK；bpm120/native170 -> r=0.706，
    # 候选最近 1.0 的是 0.706（越界），r*2=1.412（越界）→ 淘汰
    assert _best_play_rate(120, 120) == 1.0
    assert _best_play_rate(120, 170) is None
    assert _best_play_rate(120, 60) == 1.0        # r=2.0，半速 1.0 命中
    ok_plans = [d for d in selection["dance_plan"] if d["anim"] == "/Game/D/OK"]
    assert len(ok_plans) == 2 and all(d["play_rate"] == 1.0 for d in ok_plans)
    assert all(d["anim"] != "/Game/D/BAD" for d in selection["dance_plan"])
    # 镜头 / 灯光 / PP 覆盖全部段落
    assert selection["shot_plan"] and selection["pp_plan"] and selection["light_plan"]
    assert selection["shot_plan"][0]["cam_tag"] == "Wide"
    # 特效硬性能量：Intro 能量1 → FX_SPARK(energy5) 满足，但 section 只有 Drop 命中
    assert all(p["preset"] == "/Game/F/S" for p in selection["fx_plan"]) or not selection["fx_plan"]
    print("mv_song_match selftest: PASS "
          f"(sections={len(song['sections'])} shots={len(selection['shot_plan'])} "
          f"dance_plans={len(selection['dance_plan'])}, rate-elimination verified)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="MV 资产匹配打分 → selection.json")
    parser.add_argument("--song", required=True, help="song_analysis.json 路径")
    parser.add_argument("--library", help="mv_library.csv 路径（默认契约层内置库）")
    parser.add_argument("--out", help="selection.json 输出路径")
    args = parser.parse_args(argv)

    try:
        with open(args.song, "r", encoding="utf-8-sig") as fh:
            song = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"[SongMatch] FAIL 读取/解析 {args.song}: {exc}")
        return 1
    rows = contract.load_library(args.library)
    lib_errors = contract.validate_library(rows, contract.load_tag_dictionary())
    if lib_errors:
        print("library 校验警告:", *lib_errors, sep="\n  - ")

    selection, notes = build_selection(song, rows)
    rendered = json.dumps(selection, ensure_ascii=False, indent=2)
    print(rendered)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(rendered + "\n")
        print(f"written -> {args.out}")
    try:
        write_report("SongMatch_result.txt",
                     f"[SongMatch] {song.get('id')} plan generated\n" + "\n".join(notes) + "\n")
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    if len(sys.argv) <= 1:
        raise SystemExit(_selftest())
    raise SystemExit(main())
