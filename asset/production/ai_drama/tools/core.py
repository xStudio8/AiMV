# -*- coding: utf-8 -*-
"""AI短剧两阶段管线 - 核心库：加载、引用完整性校验、增量hash、渲染调度。
阶段1(解析)产出本目录 JSON；阶段2(渲染)消费本模块生成的 render_manifest。
"""
import json, hashlib, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _p(rel): return os.path.join(ROOT, rel.replace("/", os.sep))

def load(rel):
    with open(_p(rel), "r", encoding="utf-8") as f:
        return json.load(f)

# ---------- 季层优先的集/季迭代器 ----------
# 规则：series 有 seasons[] 时，以各 season.json 的 episodes[] 为权威集清单；
#       无 seasons[]（单季短剧）时，回退到内联 series["episodes"]。
# 这样数据结构唯一权威源在季层，内联仅作回退，避免双写不一致。
def iter_seasons(series, base):
    """产出 (season_id, season_no, season_dict_or_None)。
    无季层时产出一个 (None, 1, None) 表示“内联单季”。"""
    seasons = series.get("seasons")
    if seasons:
        for s in sorted(seasons, key=lambda x: x.get("season_no", 0)):
            sp = s.get("path")
            try:
                sd = load(base.replace("/series.json", "").rstrip("/") + "/" + sp) if sp else None
            except Exception:
                sd = None
            yield s.get("season_id"), s.get("season_no"), sd
    else:
        yield None, 1, None

def iter_episodes(series, base):
    """季层优先产出 episode 元数据 dict（补上 season_id/season_no 归属）。
    无季层时回退内联 series['episodes']。base 为 series.json 所在目录(相对ROOT)。"""
    base_dir = base.replace("series.json", "").rstrip("/")
    seasons = series.get("seasons")
    if seasons:
        for sid, sno, sd in iter_seasons(series, base):
            if not sd:
                # 季文件缺失：降级读内联里属于该季区间的集
                rng = None
                for s in seasons:
                    if s.get("season_id") == sid:
                        rng = s.get("episode_range"); break
                for ep in series.get("episodes", []):
                    if rng and rng[0] <= ep.get("ep", 0) <= rng[1]:
                        yield {**ep, "season_id": sid, "season_no": sno}
                continue
            for ep in sd.get("episodes", []):
                yield {**ep, "season_id": sid, "season_no": sno}
    else:
        for ep in series.get("episodes", []):
            yield {**ep, "season_id": None, "season_no": 1}

# ---------- 引用完整性：哪些字段进hash(影响画面)，哪些不进(仅元数据) ----------
HASH_KEYS = ["duration_sec", "camera", "characters", "action_id", "dialogue_id"]
META_KEYS = ["hash"]  # 不进hash：旧hash、备注等

def shot_hash(shot):
    """只对影响画面的字段做稳定hash -> 改备注不触发重渲"""
    core = {k: shot.get(k) for k in HASH_KEYS if k in shot}
    raw = json.dumps(core, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]

# ---------- 引用完整性校验 ----------
def validate():
    ws = load("workspace.json")
    errs, warns = [], []
    char_idx = load("library/characters/_index.json")
    known_chars = {e["char_id"]: e for e in char_idx["entries"]}
    # 对白库/动作库索引(可选：不存在则视为空，向后兼容5部短剧)
    try:
        dl_idx = load("library/dialogue/_index.json")
        known_dialogue = {e["dialogue_id"] for e in dl_idx["entries"]}
    except Exception:
        known_dialogue = set()
    try:
        ac_idx = load("library/actions/_index.json")
        known_action = {e["action_id"] for e in ac_idx["entries"]}
    except Exception:
        known_action = set()
    profiles = set(ws["style_profiles"].keys())
    series_list = ws["series_index"]

    for s in series_list:
        sp = s.get("style_profile")
        if sp and sp not in profiles:
            errs.append(f"[{s['series_id']}] style_profile '{sp}' 未在 workspace 定义")
        try:
            series = load(s["path"])
        except Exception as e:
            errs.append(f"[{s['series_id']}] 无法读取 {s['path']}: {e}"); continue
        # 演员必须是已知角色
        for cid in series.get("cast", []):
            if cid not in known_chars:
                errs.append(f"[{s['series_id']}] cast 引用未知角色 {cid}")
        # 收集全剧所有集(跨季)用于连续性交叉校验
        all_eps = list(iter_episodes(series, s["path"]))
        known_ep_ids = {e["episode_id"] for e in all_eps}
        for ep in all_eps:
            # 连续性链路：continuity_from 必须指向真实存在的上一集(可跨季)
            cf = ep.get("continuity_from")
            if cf and cf not in known_ep_ids:
                errs.append(f"[{ep['episode_id']}] continuity_from={cf} 不存在")
            # 逐集检查
            try:
                epd = load(s["path"].replace("series.json", "") + ep["path"])
            except Exception:
                epd = None
            if not epd:
                # 季清单声明了本集，但 episode.json 未落盘 -> 悬空引用(曾漏检)
                errs.append(f"[{ep.get('episode_id')}] 季清单已声明但 episode.json 缺失: {ep.get('path')}")
                continue
            if epd:
                for ci in epd.get("cast_in_episode", []):
                    cid = ci["char_id"]; var = ci.get("variant", "base")
                    if cid not in known_chars:
                        errs.append(f"[{ep['episode_id']}] 引用未知角色 {cid}"); continue
                    master = load("library/characters/" + known_chars[cid]["master"])
                    if var != "base" and var not in master.get("variants", {}):
                        errs.append(f"[{ep['episode_id']}] {cid} 引用未定义变体 {var}")
                for sc in epd.get("scenes", []):
                    for sh in sc.get("shots", []):
                        # 镜头角色必须在集cast里
                        epchars = {c["char_id"] for c in epd.get("cast_in_episode", [])}
                        for c in sh.get("characters", []):
                            if c not in epchars:
                                warns.append(f"[{sh['shot_id']}] 镜头角色 {c} 不在本集cast")
                        # 对白引用完整性：dialogue_id 必须在对白库
                        did = sh.get("dialogue_id")
                        if did and did not in known_dialogue:
                            errs.append(f"[{sh['shot_id']}] dialogue_id={did} 未在对白库登记")
                        # 动作引用完整性：action_id 必须在动作库
                        aid = sh.get("action_id")
                        if aid and aid not in known_action:
                            errs.append(f"[{sh['shot_id']}] action_id={aid} 未在动作库登记")
    return ws, errs, warns

# ---------- 渲染调度：拍平所有镜头为可并行任务，附后端解析 ----------
def build_manifest():
    ws = load("workspace.json")
    cam = load("schemas/camera_language.json")
    tasks = []
    for s in ws["series_index"]:
        if s.get("status") == "parsing":
            continue  # 只调度已过解析的
        series = load(s["path"])
        profile = ws["style_profiles"].get(s.get("style_profile"), {})
        backend = profile.get("backend", ws["defaults"]["render_backend"])
        base = s["path"].replace("series.json", "")
        for ep in iter_episodes(series, s["path"]):
            if ep.get("status") not in ("rendering", "rendered", "pending"):
                continue
            try:
                epd = load(base + ep["path"])
            except Exception:
                continue  # 解析中/文件缺失的集跳过调度
            for sc in epd.get("scenes", []):
                for sh in sc.get("shots", []):
                    st = sh["camera"]["type"]; mv = sh["camera"]["move"]
                    tasks.append({
                        "shot_id": sh["shot_id"],
                        "series_id": s["series_id"], "genre": s["genre"],
                        "season_id": ep.get("season_id"), "season_no": ep.get("season_no"),
                        "ep": epd["ep"], "backend": backend,
                        "fps": epd.get("fps", profile.get("fps")),
                        "resolution": profile.get("resolution"),
                        "camera_ue": cam["shot_type"].get(st, {}).get("ue"),
                        "camera_blender": cam["shot_type"].get(st, {}).get("blender"),
                        "move_ue": cam["camera_move"].get(mv, {}).get("ue"),
                        "move_blender": cam["camera_move"].get(mv, {}).get("blender"),
                        "computed_hash": shot_hash(sh),
                        "stored_hash": sh.get("hash"),
                        "dirty": shot_hash(sh) != sh.get("hash"),
                    })
    return tasks

if __name__ == "__main__":
    ws, errs, warns = validate()
    print("=== 校验 ===")
    print("错误:", len(errs), "警告:", len(warns))
    for e in errs[:20]: print("  E", e)
    for w in warns[:20]: print("  W", w)
    tasks = build_manifest()
    print("\n=== 调度清单 ===", len(tasks), "个镜头任务")
    bybe = {}
    for t in tasks: bybe.setdefault(t["backend"], []).append(t)
    for be, ts in bybe.items(): print(f"  后端 {be}: {len(ts)} 镜头")
    dirty = [t for t in tasks if t["dirty"]]
    print("  需重渲(dirty):", len(dirty))
