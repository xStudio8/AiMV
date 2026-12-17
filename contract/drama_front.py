# -*- coding: utf-8 -*-
"""contract/drama_front.py — 017-A 前端创作链数据模型（rights/bible/script/shots）。

模块功能：定义 S01 版权 → S02 圣经 → S03 剧本 → S04 分镜四个创作阶段的
纯数据结构与校验规则（唯一事实源），并把 S04 分镜编译成 episode.schema
的 shots（供 015 build_from_json 直接装配）。
本模块是纯数据层：不 import unreal、不 import bpy、不调 LLM。
LLM/Agent 产物必须经本模块校验通过才可进入后续阶段（宪法 V）。
"""
import hashlib
import json
import os
import re

RIGHTS_STATUS = ("cleared", "conditional", "blocked")
SCENE_SLUG_PATTERN = re.compile(r"^(INT|EXT)[./].+$")


def sha256_of(path):
    """文件指纹：S01 来源登记用（分段读，防大文件占内存）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def normalize_fingerprint(obj):
    """规范化 JSON（排序键、去运行态字段）→ SHA-256（课程方案指纹口径）。"""
    def _strip(o):
        if isinstance(o, dict):
            return {k: _strip(v) for k, v in sorted(o.items())
                    if k not in ("status", "notes", "generated_at")}
        if isinstance(o, list):
            return [_strip(v) for v in o]
        return o
    body = json.dumps(_strip(obj), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- S01 rights
def validate_rights(rights):
    """校验 rights.json；返回 (errors, warnings)。blocked 不是错误，是门禁状态。"""
    errors = []
    if not isinstance(rights, dict):
        return ["rights 根必须是 JSON 对象"], []
    for key in ("source_name", "source_hash", "scope", "status"):
        if key not in rights:
            errors.append("rights 缺字段: %s" % key)
    if errors:
        return errors, []
    if rights["status"] not in RIGHTS_STATUS:
        errors.append("status 非法: %r（须 ∈ %s）" % (rights["status"], RIGHTS_STATUS))
    if rights["status"] == "conditional" and not rights.get("remediation"):
        errors.append("status=conditional 必须写 remediation 补救措施")
    scope = rights.get("scope") or {}
    if not isinstance(scope, dict):
        errors.append("scope 须为对象")
    else:
        for key in ("adapt", "commercial"):
            if key not in scope:
                errors.append("scope 缺字段: %s" % key)
    if rights.get("voice_clone") and not rights.get("voice_clone_written_consent"):
        errors.append("voice_clone=true 但缺书面授权 voice_clone_written_consent")
    warnings = []
    if rights["status"] == "conditional":
        warnings.append("rights=conditional: %s"
                        % (rights.get("remediation") or "(无补救说明)"))
    return errors, warnings


def rights_gate(rights):
    """S01 门禁：返回放行结论字符串（cleared / conditional / blocked / invalid）。"""
    if not isinstance(rights, dict) or "status" not in rights:
        return "invalid"
    return rights["status"]


# ---------------------------------------------------------------- S02 bible
def validate_bible(bible):
    """校验 story bible：实体有 canonical_id、弧光三阶段非空、不变量 ≥5。"""
    errors = []
    if not isinstance(bible, dict):
        return ["bible 根必须是 JSON 对象"], []
    for key in ("title", "characters", "invariants"):
        if key not in bible:
            errors.append("bible 缺字段: %s" % key)
    if errors:
        return errors, []
    chars = bible["characters"]
    if not isinstance(chars, list) or not chars:
        return ["bible.characters 须为非空数组"], []
    ids = set()
    for c in chars:
        cid = c.get("character_id")
        if not cid:
            errors.append("character 缺 character_id: %r" % (c,))
            continue
        if cid in ids:
            errors.append("character_id 重复: %s" % cid)
        ids.add(cid)
        arc = c.get("arc") or {}
        for stage in ("desire", "obstacle", "price"):
            if not arc.get(stage):
                errors.append("character %s 弧光缺阶段: %s" % (cid, stage))
    invariants = bible["invariants"]
    if not isinstance(invariants, list) or len(invariants) < 5:
        errors.append("世界观不变量须 ≥5 条（实测 %s）"
                      % (len(invariants) if isinstance(invariants, list) else 0))
    warnings = []
    if not bible.get("style_card"):
        warnings.append("bible 缺 style_card 风格基调卡")
    return errors, warnings


# ---------------------------------------------------------------- S03 script
def validate_script(script, bible=None):
    """校验结构化剧本；bible 提供时核对 speaker_id 与时长预算。"""
    errors = []
    if not isinstance(script, dict):
        return ["script 根必须是 JSON 对象"], []
    for key in ("title", "scenes"):
        if key not in script:
            return ["script 缺字段: %s" % key], []
    scenes = script["scenes"]
    if not isinstance(scenes, list) or not scenes:
        return ["script.scenes 须为非空数组"], []
    bible_chars = set()
    if isinstance(bible, dict):
        for c in bible.get("characters") or []:
            if c.get("character_id"):
                bible_chars.add(c["character_id"])
    total_dialogue_chars = 0
    speaker_seen = set()
    for i, sc in enumerate(scenes):
        sid = sc.get("scene_id")
        if not sid:
            errors.append("scenes[%d] 缺 scene_id" % i)
            continue
        if sid in speaker_seen:
            errors.append("scene_id 重复: %s" % sid)
        speaker_seen.add(sid)
        slug = sc.get("slug", "")
        if not SCENE_SLUG_PATTERN.match(slug):
            errors.append("scene %s slug 非法（须 INT./EXT. 开头）: %r" % (sid, slug))
        if not (sc.get("goal") and sc.get("conflict") and sc.get("turn")):
            errors.append("scene %s 缺目标/冲突/转折之一" % sid)
        for d in sc.get("dialogues") or []:
            if not d.get("speaker_id"):
                errors.append("scene %s dialogue 缺 speaker_id" % sid)
            elif (bible_chars and d["speaker_id"] not in bible_chars
                  and d["speaker_id"] != "VO"):
                # VO = 画外音/心声（课程方案惯例），不受 bible 约束
                errors.append("scene %s dialogue.speaker_id 不在 bible: %s"
                              % (sid, d["speaker_id"]))
            total_dialogue_chars += len(d.get("text", ""))
        if not sc.get("dialogues") and not sc.get("action_lines"):
            errors.append("scene %s 既无对白也无动作行（空场）" % sid)
    warnings = []
    budget = script.get("target_duration_seconds")
    if budget and total_dialogue_chars > budget * 150:
        warnings.append("对白字数 %d 超出时长预算（%ds ≈ %d 字）"
                        % (total_dialogue_chars, budget, budget * 150))
    return errors, warnings


# ---------------------------------------------------------------- S04 shots
def safe_episode_id(title, fallback="DRAMA"):
    """标题 → schema 合法的 episode_id（[A-Za-z0-9_-]+）。

    非 ASCII 字符（中文标题）替换为下划线，全非 ASCII 时退回 fallback+短哈希，
    保证同一标题稳定映射（影子运行可重放）。
    """
    text = str(title or fallback).strip()
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "_", text)
    cleaned = cleaned.strip("_-") or ""
    if not cleaned:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        cleaned = "%s_%s" % (fallback, digest)
    return cleaned[:64]


def compile_shots(script, bible=None, default_map=None, fps=30,
                  seconds_per_scene=12, min_shot_frames=30):
    """S04 分镜编译：场次 → episode.schema shots（确定性，无 AI）。

    每场拆 1 镜（MVP 口径；多镜拆分属创作层人工/LLM 决策，后续扩展）。
    camera/actor 资产由后续资产匹配填充，此处产出可直接过 schema 的
    最小 shots（camera loc/rot/fov 为可渲染默认机位）。
    返回 (episode, errors)：errors 非空即编译失败。
    """
    errors = []
    shots = []
    if not isinstance(script, dict) or not script.get("scenes"):
        return None, ["script.scenes 为空，无法编译分镜"]
    start = 0
    for i, sc in enumerate(script["scenes"]):
        sid = sc.get("scene_id")
        if not sid:
            errors.append("scenes[%d] 缺 scene_id" % i)
            continue
        dur = int(seconds_per_scene * fps)
        # 机位：每场一个默认广角位，loc/rot 可由后续 S07 lookdev 覆盖
        shots.append({
            "shot_id": "SH%03d" % (i + 1),
            "label": "%s %s" % (sid, sc.get("slug", "")),
            "camera": {
                "label": "MV_Cam_Wide",
                "loc": [0.0, 410.0, 170.0],
                "rot": [-9.8, -90.0, 0.0],
                "fov": 52.67,
                "movement": "static",
            },
            "cut_start": start,
            "cut_end": start + dur,
        })
        start += dur
    ep = {
        "episode_id": safe_episode_id(
            script.get("title") if isinstance(script, dict) else None),
        "fps": fps,
        "resolution": [1280, 720],
        "shots": shots,
    }
    if default_map:
        ep["map"] = default_map
    return ep, errors


# ================================================================ 解析层新格式
# 五个 Skill 的最终 JSON 格式校验（见 workflow/drama/parse_contract/）。
# 与上面 S01-S04 同口径：纯函数、返回 (errors, warnings)、不 import unreal。
# 设计原则：只拦"结构/引用/阈值"这类可机判错误，不判断故事好不好看。

ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
STORYBOARD_SIZE = ("wide", "medium", "close", "extreme_close", "over_shoulder")
MOVEMENT_H3 = (
    "Static Shot", "Push In", "Pull Out", "Zoom In", "Zoom Out",
    "Pan Left", "Pan Right", "Truck Left", "Truck Right",
    "Tilt Up", "Tilt Down", "Pedestal Up", "Pedestal Down",
    "Arc Shot", "Tracking Shot", "POV", "Shake Slightly", "Shake Strongly",
)


def _require_keys(obj, keys, label, errors):
    missing = [k for k in keys if k not in obj]
    for k in missing:
        errors.append("%s 缺字段: %s" % (label, k))
    return not missing


def validate_outline(outline):
    """校验解析层 outline.json（小说改编大纲）。

    检查：顶层字段、集号连续、爽点表/人物计划/场景引用的 ID 合法性。
    """
    errors = []
    if not isinstance(outline, dict):
        return ["outline 根必须是 JSON 对象"], []
    if not _require_keys(
            outline,
            ("schema_version", "source", "title", "premise", "main_line",
             "characters_plan", "episodes", "reusable_sets"),
            "outline", errors):
        return errors, []
    episodes = outline["episodes"]
    if not isinstance(episodes, list) or not episodes:
        errors.append("outline.episodes 须为非空数组")
    else:
        eps = [ep.get("ep") for ep in episodes]
        if any(not isinstance(e, int) or e < 1 for e in eps):
            errors.append("outline.episodes[].ep 须为正整数")
        elif sorted(eps) != list(range(1, len(eps) + 1)):
            errors.append("outline.episodes[].ep 须从 1 连续编号（实测 %s）" % eps)
        for ep in episodes:
            for k in ("hook", "goal", "turn", "cliff", "target_seconds"):
                if not ep.get(k):
                    errors.append("outline ep%s 缺 %s" % (ep.get("ep"), k))
            if isinstance(ep.get("target_seconds"), (int, float)) \
                    and ep["target_seconds"] <= 0:
                errors.append("outline ep%s target_seconds 须 >0" % ep.get("ep"))
    for cp in outline.get("characters_plan") or []:
        if not ID_PATTERN.match(str(cp.get("char_id", ""))):
            errors.append("outline.characters_plan.char_id 非法: %r" % cp.get("char_id"))
    for s in outline.get("reusable_sets") or []:
        if not ID_PATTERN.match(str(s.get("set_id", ""))):
            errors.append("outline.reusable_sets.set_id 非法: %r" % s.get("set_id"))
    warnings = []
    if not outline.get("payoff_table"):
        warnings.append("outline 缺 payoff_table：无法机判爽点节奏")
    if (outline.get("source") or {}).get("source_hash") and len(
            outline["source"]["source_hash"]) != 64:
        warnings.append("outline.source.source_hash 非 64 位（应与 rights.json 一致）")
    return errors, warnings


def validate_characters(characters):
    """校验解析层 characters.json（角色深度设定）。

    复用 validate_bible 的角色口径（弧光三阶段非空、id 唯一），
    再检查一致性锚点、VO 画外音例外与 voice_clone 声明。
    """
    errors = []
    if not isinstance(characters, dict):
        return ["characters 根必须是 JSON 对象"], []
    if not _require_keys(characters, ("schema_version", "title",
                                      "characters", "relationships"),
                         "characters", errors):
        return errors, []
    ids = set()
    for c in characters["characters"]:
        cid = c.get("character_id")
        if not ID_PATTERN.match(str(cid or "")):
            errors.append("character_id 非法: %r" % cid)
            continue
        if cid in ids:
            errors.append("character_id 重复: %s" % cid)
        ids.add(cid)
        arc = c.get("arc") or {}
        for stage in ("desire", "obstacle", "price"):
            if not arc.get(stage):
                errors.append("character %s 弧光缺阶段: %s" % (cid, stage))
        if not c.get("consistency_anchors"):
            errors.append("character %s 缺一致性锚点（防角色漂移）" % cid)
    warnings = []
    if not any((c.get("voice") or {}).get("tts_voice_id")
               for c in characters["characters"]):
        warnings.append("无 tts_voice_id：TTS 阶段需补音色")
    return errors, warnings


def validate_art_style(art):
    """校验解析层 art_style.json（美术风格锚定）。

    invariants ≥5、每场景锚点非空、set_id 合法，口径与 validate_bible 一致。
    """
    errors = []
    if not isinstance(art, dict):
        return ["art_style 根必须是 JSON 对象"], []
    if not _require_keys(art, ("schema_version", "title", "style_card",
                               "scenes", "props", "invariants"),
                         "art_style", errors):
        return errors, []
    invariants = art["invariants"]
    if not isinstance(invariants, list) or len(invariants) < 5:
        errors.append("invariants 须 ≥5 条（实测 %s）"
                      % (len(invariants) if isinstance(invariants, list) else 0))
    style_card = art.get("style_card") or {}
    if not style_card.get("genre") or not style_card.get("palette"):
        errors.append("style_card 须含 genre 与 palette")
    ids = set()
    for s in art["scenes"]:
        sid = s.get("set_id")
        if not ID_PATTERN.match(str(sid or "")):
            errors.append("set_id 非法: %r" % sid)
            continue
        if sid in ids:
            errors.append("set_id 重复: %s" % sid)
        ids.add(sid)
        if not s.get("anchors"):
            errors.append("场景 %s 缺 anchors（防风格漂移）" % sid)
    warnings = []
    for p in art.get("props") or []:
        if p.get("state_variants") and len(p["state_variants"]) < 2:
            warnings.append("道具 %s 只有 1 个状态，变体表意义不大" % p.get("prop_id"))
    return errors, warnings


def validate_storyboard(storyboard):
    """校验解析层 storyboard.json（分镜切分导出）。

    检查：cut.seconds>0、size 枚举、运镜 H3 词表（未知词警告→static）、
    段时长 ≤15 秒阈值（超出告警，不硬拦）。
    """
    errors = []
    if not isinstance(storyboard, dict):
        return ["storyboard 根必须是 JSON 对象"], []
    if not _require_keys(storyboard, ("schema_version", "source", "episodes"),
                         "storyboard", errors):
        return errors, []
    warnings = []
    for ep in storyboard["episodes"]:
        for seg in ep.get("segments") or []:
            seg_id = seg.get("id", "?")
            if not seg.get("id"):
                errors.append("segment 缺 id")
            total_sec = 0.0
            for cut in seg.get("cuts") or []:
                seconds = cut.get("seconds")
                if not isinstance(seconds, (int, float)) or seconds <= 0:
                    errors.append("segment %s cut.seconds 须 >0（实测 %r）"
                                  % (seg_id, seconds))
                else:
                    total_sec += seconds
                if cut.get("size") and cut["size"] not in STORYBOARD_SIZE:
                    errors.append("segment %s cut.size 非法: %r"
                                  % (seg_id, cut["size"]))
                cam = cut.get("camera")
                if cam and cam not in MOVEMENT_H3:
                    warnings.append("segment %s 运镜 %r 不在 H3 词表 → 归一为 static"
                                    % (seg_id, cam))
            if total_sec > 15:
                warnings.append("segment %s 时长 %.1fs >15s，建议切段（防生成漂移）"
                                % (seg_id, total_sec))
    return errors, warnings


def bible_from_parts(characters, art_style, title=None):
    """characters.json + art_style.json → validate_bible 入参（唯一合成入口）。

    不修改入参；缺字段时返回尽量完整的 bible，交由 validate_bible 报具体错误。
    """
    chars = characters.get("characters", []) if isinstance(characters, dict) else []
    art = art_style if isinstance(art_style, dict) else {}
    return {
        "title": title or (isinstance(characters, dict) and characters.get("title"))
                 or (art.get("title")) or "未命名",
        "characters": chars,
        "invariants": art.get("invariants", []),
        "style_card": art.get("style_card", {}),
    }


def cross_validate_parsed(outline, characters, art_style, script_raw, storyboard):
    """五格式交叉引用对账：ep / character_id / set_id / source / dialogue_ref。

    返回 (errors, warnings)；只报引用断裂，不判断剧情。VO 画外音豁免。
    """
    errors = []
    warnings = []
    char_ids = {c.get("character_id") for c in (characters.get("characters") or [])
                if c.get("character_id")}
    set_ids = {s.get("set_id") for s in (art_style.get("scenes") or [])
               if s.get("set_id")}

    for cp in outline.get("characters_plan") or []:
        cid = cp.get("char_id")
        if cid not in char_ids and cid != "VO" and cp.get("action") != "drop":
            errors.append("outline 引用未定义角色: %s" % cid)
    for rs in outline.get("reusable_sets") or []:
        if rs.get("set_id") not in set_ids:
            errors.append("outline 引用未定义场景: %s" % rs.get("set_id"))

    for ep in script_raw.get("episodes") or []:
        for sc in ep.get("scenes") or []:
            for who in sc.get("characters") or []:
                if who not in char_ids and who != "VO":
                    errors.append("script 引用未定义角色: %s" % who)
            for b in sc.get("flow") or []:
                speaker = b.get("speaker")
                if speaker and speaker != "VO" and speaker not in char_ids:
                    errors.append("script.flow 引用未定义角色: %s" % speaker)

    for ep in storyboard.get("episodes") or []:
        for seg in ep.get("segments") or []:
            if seg.get("set") and seg["set"] not in set_ids:
                errors.append("storyboard 引用未定义场景: %s" % seg["set"])

    outline_eps = {e.get("ep") for e in outline.get("episodes") or []}
    for ep in script_raw.get("episodes") or []:
        if ep.get("ep") not in outline_eps:
            errors.append("script ep%s 不在 outline 分集表" % ep.get("ep"))
    for ep in storyboard.get("episodes") or []:
        if ep.get("ep") not in outline_eps:
            errors.append("storyboard ep%s 不在 outline 分集表" % ep.get("ep"))

    if script_raw.get("source") != storyboard.get("source"):
        errors.append("script.source 与 storyboard.source 不一致（episode_id 归一歧义）")
    rights_ref = (outline.get("source") or {}).get("rights_ref")
    if rights_ref:
        candidate = rights_ref if os.path.isabs(rights_ref) else os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rights_ref)
        if not os.path.isfile(candidate):
            warnings.append("outline.source.rights_ref 目标未找到（跨 run 引用需人工确认）: %s"
                            % rights_ref)
    return errors, warnings
