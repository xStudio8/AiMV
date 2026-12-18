import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = json.loads((ROOT / "storyboard" / "storyboard-seed.json").read_text(encoding="utf-8"))
SCRIPT = json.loads((ROOT / "script" / "script.json").read_text(encoding="utf-8"))

SIZE_ZH = {
    "extreme-wide": "大远景",
    "wide": "全景",
    "medium": "中景",
    "close": "特写",
    "extreme-close": "大特写",
}
LENS = {
    "extreme-wide": "24mm 广角，深景深",
    "wide": "35mm 广角，中景深",
    "medium": "50mm 标准，中浅景深",
    "close": "85mm 长焦，浅景深",
    "extreme-close": "100mm 微距，极浅景深",
}
SPEAKER_NAMES = {"C25": "洪太尉", "C16": "高俅", "C04": "鲁达"}
GENERIC_SPEAKERS = {"C25": "红袍钦差", "C16": "紫袍官员", "C04": "魁梧提辖"}
BANNED = ["高俅", "高太尉", "洪太尉", "洪信", "鲁智深", "鲁达", "鲁提辖", "花和尚"]

REPLACEMENTS = [
    ("少华山的三名头领", "三名山寨头领"),
    ("住持真人", "年老道士"),
    ("洪太尉", "红袍钦差"),
    ("高太尉", "紫袍官员"),
    ("高俅", "紫袍官员"),
    ("鲁提辖", "魁梧提辖"),
    ("鲁智深", "魁梧提辖"),
    ("鲁达", "魁梧提辖"),
    ("花和尚", "魁梧提辖"),
    ("王教头", "风尘仆仆的教头"),
    ("王进", "风尘仆仆的教头"),
    ("史进", "年轻庄主"),
    ("金翠莲", "年轻女子"),
    ("郑屠", "肉铺掌柜"),
    ("洒家", "提辖"),
    ("本官", "官员"),
]

SCENE_INFO = {
    (1, 1): {
        "name": "龙虎山",
        "lighting": "阴云压山",
        "blocking": "本段开场时红袍钦差在伏魔殿石门前，面向殿门，年老道士与几名道士在石阶下，双方相距约五步。",
        "soundscape": "山风压过古柏，铜铃乱响，石门与铁锁发出沉闷碰撞声，远处有闷雷滚动",
    },
    (1, 2): {
        "name": "龙虎山",
        "lighting": "夜雷",
        "blocking": "本段开场时红袍钦差在伏魔殿石阶上，官帽歪斜，面向山下，年老道士瘫坐在石阶旁。",
        "soundscape": "雷声滚过山头，雨点打在石阶上，脚步踉跄，断枝落地，铜铃在风里乱响",
    },
    (2, 1): {
        "name": "东京汴梁",
        "lighting": "清晨薄雾",
        "blocking": "本段开场时紫袍官员在正堂门口，面向廊下的教头，两人相距约三步；教头抱兵书站在廊柱旁。",
        "soundscape": "清晨薄雾里的廊下脚步声，官袍摩擦声，远处城门开启的吱呀声与马蹄声",
    },
    (2, 2): {
        "name": "西岳华山",
        "lighting": "山巅冷雾",
        "blocking": "本段开场时年轻庄主在崖边空地中央，面向石阶口，风尘仆仆的教头扶着老母站在约五步外。",
        "soundscape": "山风穿过崖边古松，木棒破风声，酒碗碰撞声与清晨密集的马蹄声",
    },
    (3, 1): {
        "name": "西岳华山",
        "lighting": "山巅冷雾",
        "blocking": "本段开场时魁梧提辖在街口中央，面向跪地的父女，相距约两步；年轻庄主站在街角。",
        "soundscape": "街口人声压低，女子压抑的哭声，衣料摩擦声与远处急促的铜锣声",
    },
    (3, 2): {
        "name": "西岳华山",
        "lighting": "山巅冷雾",
        "blocking": "本段开场时魁梧提辖站在肉案前，肉铺掌柜在案后，两人相距约两步。",
        "soundscape": "肉案剁肉声，荷叶摩擦声，拳头击打声，人群惊叫与急促的铜锣声",
    },
}

MOVEMENT_WORDS = ["跑", "冲", "围", "散", "劈", "越过", "滚", "摔倒", "打翻", "涌来", "扎进", "奔", "城门", "星光"]
DETAIL_WORDS = ["锈锁", "断锁", "封条", "石碑", "茶盏", "木棒", "酒碗", "铜锣", "官帽", "鞋", "铁锁", "香炉", "剔骨刀"]

# Map script deliveries for frame prompts.
DELIVERIES = {}
for ep in SCRIPT["episodes"]:
    for si, sc in enumerate(ep["scenes"], 1):
        for bi, b in enumerate(sc["flow"], 1):
            if "line" in b:
                DELIVERIES[(ep["ep"], si, bi)] = b.get("delivery", "")


def genericize(text):
    out = text
    for a, b in REPLACEMENTS:
        out = out.replace(a, b)
    return out


def speaker_label(speaker):
    return GENERIC_SPEAKERS.get(speaker, "画外音")


def frame_speaker(speaker, delivery):
    if speaker in SPEAKER_NAMES:
        return SPEAKER_NAMES[speaker]
    return f"画外音，{delivery}" if delivery else "画外音"


def present_cast(ep_no, scene_idx, beats):
    if ep_no == 1:
        keys = ["洪太尉", "本官", "钦差", "官帽", "鞋", "门槛", "他"]
        return ["C25"] if any(b.get("speaker") == "C25" or any(k in b["text"] for k in keys) for b in beats) else []
    if ep_no == 2:
        if scene_idx == 1:
            keys = ["高俅", "高太尉", "本官", "玉笏", "官袍", "茶盏", "差役"]
            return ["C16"] if any(b.get("speaker") == "C16" or any(k in b["text"] for k in keys) for b in beats) else []
        return []
    if ep_no == 3:
        if scene_idx == 1:
            return ["C04"]
        ns = [b["n"] for b in beats]
        return ["C04"] if any(2 <= n <= 23 or n == 25 for n in ns) else []
    return []


def trim_end(text):
    return text.rstrip("。；，,; ")


def make_frame(ep_no, scene_idx, lighting, beats, size):
    scene = SCENE_INFO[(ep_no, scene_idx)]
    parts = []
    for b in beats:
        if b["kind"] == "action":
            parts.append(trim_end(b["text"]))
        else:
            delivery = DELIVERIES.get((ep_no, scene_idx, b["n"]), "")
            parts.append(f"{frame_speaker(b.get('speaker'), delivery)}开口")
    body = "，".join(parts)
    return f"{SIZE_ZH[size]}，{scene['name']}，{lighting}，{body}。"


def make_shot(ep_no, scene_idx, beats, camera, size):
    scene = SCENE_INFO[(ep_no, scene_idx)]
    camera_phrase = {
        "Static Shot": "固定镜头，",
        "Push In": "镜头缓缓推近，",
        "Pull Out": "镜头缓缓拉远，",
        "Tracking Shot": "镜头平稳跟拍，",
        "Tilt Up": "镜头向上仰摇，",
    }[camera]
    parts = []
    for b in beats:
        if b["kind"] == "action":
            parts.append(trim_end(genericize(b["text"])))
        elif b.get("speaker") == "VO":
            parts.append("画外音开口说话")
        else:
            parts.append(f"{speaker_label(b.get('speaker'))}开口说话")
    body = "；".join(parts)
    return f"{camera_phrase}{scene['name']}{scene['lighting']}的背景下，{body}。"


def make_h3_line(ep_no, scene_idx, beats, camera):
    scene = SCENE_INFO[(ep_no, scene_idx)]
    camera_phrase = {
        "Static Shot": "固定镜头，",
        "Push In": "镜头缓缓推近，",
        "Pull Out": "镜头缓缓拉远，",
        "Tracking Shot": "镜头平稳跟拍，",
        "Tilt Up": "镜头向上仰摇，",
    }[camera]
    parts = []
    for b in beats:
        if b["kind"] == "action":
            parts.append(trim_end(genericize(b["text"])))
        elif b.get("speaker") == "VO":
            parts.append(f"画外音说（唇形完全闭合）：<d>[Chinese] {b['text']}</d>")
        else:
            parts.append(f"{speaker_label(b.get('speaker'))}开口说话：<d>[Chinese] {b['text']}</d>")
    body = "；".join(parts)
    return f"{camera_phrase}{scene['name']}{scene['lighting']}的背景下，{body}。"


def choose_size(ep_no, scene_idx, beats, is_first, is_last):
    if is_last:
        return "extreme-wide"
    if is_first:
        return "wide" if ep_no in (1, 3) else "medium"
    has_action = any(b["kind"] == "action" for b in beats)
    has_line = any(b["kind"] == "line" for b in beats)
    text = "".join(b["text"] for b in beats)
    if not has_action:
        return "close"
    if has_action and not has_line:
        if any(w in text for w in MOVEMENT_WORDS):
            return "wide"
        if any(w in text for w in DETAIL_WORDS):
            return "close"
        return "medium"
    return "medium"


def choose_camera(ep_no, scene_idx, beats, is_first, is_last, size):
    if is_first:
        return "Push In"
    if is_last:
        return "Tilt Up" if ep_no == 1 else "Pull Out"
    text = "".join(b["text"] for b in beats)
    has_action = any(b["kind"] == "action" for b in beats)
    has_line = any(b["kind"] == "line" for b in beats)
    if not has_action:
        return "Static Shot"
    if any(w in text for w in MOVEMENT_WORDS):
        return "Tracking Shot"
    if not has_line:
        return "Push In"
    return "Static Shot"


def cut_time(start_tenths):
    ms = start_tenths * 100
    m = ms // 60000
    s = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{m:02d}:{s:02d}.{rem:03d}"


def alignment_line(cut_tenths):
    if len(cut_tenths) <= 1:
        return "目标视频在 0.00 秒处完全参照图 1（来自镜头 1）。"
    parts = []
    start = 0
    for k, t in enumerate(cut_tenths, 1):
        parts.append(f"图 {k}（来自镜头 {k}）对齐目标视频 {start / 10:.2f} 秒处")
        start += t
    return "参考图与目标视频的对齐——" + "；".join(parts) + "。"


def build_cut(ep_no, scene_idx, lighting, beats, is_first, is_last):
    size = choose_size(ep_no, scene_idx, beats, is_first, is_last)
    camera = choose_camera(ep_no, scene_idx, beats, is_first, is_last, size)
    frame = make_frame(ep_no, scene_idx, lighting, beats, size)
    shot = make_shot(ep_no, scene_idx, beats, camera, size)
    chars = present_cast(ep_no, scene_idx, beats)
    subject = {"C25": "红袍钦差", "C16": "紫袍官员", "C04": "魁梧提辖"}
    subj = subject.get(chars[0], "场景主体") if chars else "场景主体"
    return {
        "beats": [beats[0]["n"], beats[-1]["n"]],
        "seconds": None,  # filled by caller
        "size": size,
        "camera": camera,
        "characters": chars,
        "props": [],
        "frame": frame,
        "shot": shot,
        "lens": LENS[size],
        "cameraPosition": f"{subj} + 平视正面",
        "composition": "三分法" if size in ("wide", "extreme-wide") else "中心构图",
        "eyeline": "对方面部" if chars else "画面主体",
        "focus": f"锁定{subj}上半身" if chars else "锁定画面主体",
        "stability": "slight-shake" if camera == "Tracking Shot" else "stable",
    }


def h3_for_segment(ep_no, scene_idx, cuts, cut_tenths, soundscape):
    lines = []
    start = 0
    for k, (cut, t) in enumerate(zip(cuts, cut_tenths), 1):
        prefix = f"[镜头 {k}] " if k == 1 else f"[镜头 {k}] 于 {cut_time(start)}，"
        lines.append(prefix + make_h3_line(ep_no, scene_idx, cut["_beats"], cut["camera"]))
        start += t
    return (
        alignment_line(cut_tenths)
        + "\n\n整体视听描述：\n"
        + "\n".join(lines)
        + "\n\n整体音景："
        + soundscape
        + "\n\n非叙事配乐：无"
    )


out_episodes = []
for ep in SEED["episodes"]:
    ep_no = ep["ep"]
    segments = []
    seg_no = 0
    for sc in ep["seedScenes"]:
        scene_idx = sc["sceneIndex"]
        lighting = sc["lighting"]
        # Greedy cuts: beat seconds sum <= 5.0; cut seconds = clamp(sum, 2, 5).
        raw_cuts = []
        cur = []
        cur_tenths = 0
        for b in sc["beats"]:
            bt = int(round(b["seconds"] * 10))
            assert bt <= 50, (ep_no, scene_idx, b["n"], bt)
            if cur and cur_tenths + bt > 50:
                raw_cuts.append((cur, cur_tenths))
                cur = []
                cur_tenths = 0
            cur.append(b)
            cur_tenths += bt
        if cur:
            raw_cuts.append((cur, cur_tenths))
        cut_tenths = [max(20, min(50, t)) for _, t in raw_cuts]

        # Greedy segments: sum <= 15.0 seconds.
        segs = []
        cur_seg = []
        cur_seg_tenths = 0
        for idx, (beats, _) in enumerate(raw_cuts):
            ct = cut_tenths[idx]
            if cur_seg and cur_seg_tenths + ct > 150:
                segs.append((cur_seg, cur_seg_tenths))
                cur_seg = []
                cur_seg_tenths = 0
            cur_seg.append(idx)
            cur_seg_tenths += ct
        if cur_seg:
            segs.append((cur_seg, cur_seg_tenths))

        total_cuts = len(raw_cuts)
        for seg_indices, seg_tenths in segs:
            seg_no += 1
            cuts = []
            for idx in seg_indices:
                beats, _ = raw_cuts[idx]
                is_first = idx == 0
                is_last = idx == total_cuts - 1
                cut = build_cut(ep_no, scene_idx, lighting, beats, is_first, is_last)
                cut["seconds"] = cut_tenths[idx] / 10
                cut["_beats"] = beats
                dlg = sum(b["seconds"] for b in beats if b["kind"] == "line")
                assert dlg <= cut["seconds"] + 1e-9, (ep_no, scene_idx, cut["seconds"], dlg)
                cuts.append(cut)
            seg_ct = [cut_tenths[i] for i in seg_indices]
            info = SCENE_INFO[(ep_no, scene_idx)]
            h3 = h3_for_segment(ep_no, scene_idx, cuts, seg_ct, info["soundscape"])
            clean_cuts = [{k: v for k, v in c.items() if k != "_beats"} for c in cuts]
            segments.append({
                "id": f"E{ep_no:02d}-{seg_no:02d}",
                "sceneIndex": scene_idx,
                "cuts": clean_cuts,
                "h3Prompt": h3,
                "blocking": info["blocking"],
                "soundscape": info["soundscape"],
            })
    out_episodes.append({"ep": ep_no, "segments": segments})

board = {
    "source": "水浒传",
    "lang": "zh",
    "aspectRatio": "16:9",
    "promptLang": "zh",
    "episodes": out_episodes,
}

# Self-checks before writing.
quote_re = re.compile(r"[{}<>（）]")
time_re = re.compile(r"\d+(?:\.\d+)?\s*(?:[–\-~至到]\s*\d+(?:\.\d+)?\s*)?秒|\d{1,2}:\d{2}")
for ep in out_episodes:
    total = 0.0
    for seg in ep["segments"]:
        st = sum(c["seconds"] for c in seg["cuts"])
        assert 0 < st <= 15.0 + 1e-9, (seg["id"], st)
        total += st
        for c in seg["cuts"]:
            assert 2 <= c["seconds"] <= 5, (seg["id"], c["seconds"])
            assert SIZE_ZH[c["size"]] in c["frame"]
            assert not quote_re.search(c["shot"]), c["shot"]
            assert not time_re.search(c["shot"]), c["shot"]
            for name in BANNED:
                assert name not in c["shot"], (seg["id"], name, c["shot"])
        for name in BANNED:
            assert name not in re.sub(r"<d>[\s\S]*?</d>", " ", seg["h3Prompt"]), (seg["id"], name)
    assert 102 <= total <= 138, (ep["ep"], total)
    print(f"ep{ep['ep']}: segments={len(ep['segments'])} cuts={sum(len(s['cuts']) for s in ep['segments'])} seconds={round(total, 1)}")

out = ROOT / "storyboard" / "storyboard.json"
out.write_text(json.dumps(board, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote", out, out.stat().st_size, "bytes")
