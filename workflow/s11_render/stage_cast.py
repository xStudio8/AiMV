# -*- coding: utf-8 -*-
"""S11-2c: 按歌的 character_pack.json 决定 MV_Stage 上哪些角色出镜。

模块功能：只改 SkeletalMeshActor 的 bHidden（名单内 False、名单外 True），
保存关卡，写报告。幂等；缺角色清单时不改任何东西并返回 warning。
不删除/移动资产，不碰灯光/相机/PPV/BP 角色。
"""
import json
import os
import time
import unreal

from contract.paths import PROJECT, SCENES, song_config_file

MAP = SCENES["stage"]
PP_JSON = os.path.join(PROJECT, "Saved", "MV", "pp_settings.json")


def song_id():
    sid = os.environ.get("MV_SONG_ID")
    if sid:
        return sid, "env:MV_SONG_ID"
    # 与 pp_config 同一事实源：meta.energy_source = config/<song_id>/suno_style.json
    try:
        with open(PP_JSON, encoding="utf-8") as f:
            src = ((json.load(f).get("meta") or {}).get("energy_source") or "")
        parts = src.replace("\\", "/").split("/")
        if len(parts) >= 2 and parts[-1] == "suno_style.json":
            return parts[-2], "pp_settings.json:meta.energy_source"
    except Exception:
        pass
    return None, None


def cast_from_config(sid):
    path = song_config_file(sid, "character_pack")
    if not os.path.isfile(path):
        return None, path, "缺 %s" % path
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    chars = doc.get("characters")
    if not chars:
        return None, path, "%s 缺 characters[]" % path
    cast = []
    for c in chars:
        if not isinstance(c, dict):
            continue
        ref = c.get("actor") or c.get("meta_human") or c.get("mesh") or c.get("skeleton")
        if not ref:
            continue
        name = str(ref).rstrip("/").split("/")[-1]
        name = name.split(".")[0]
        if name and name not in cast:
            cast.append(name)
    if not cast:
        return None, path, "%s 的角色项没有可解析的 actor/mesh 路径" % path
    return cast, path, None


def _write_report(rep):
    """S11-2 fix 内嵌调用也必须留报告，和 runner 的 Log/<date>/misc/ 同口径。"""
    out = os.path.join(PROJECT, "Saved", "MV", "Log",
                       time.strftime("%Y%m%d"), "misc", "stage_cast.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    return out


def _write_report_and_return(rep):
    _write_report(rep)
    return rep


def apply(save=True):
    sid, source = song_id()
    warnings = []
    report = {"map": MAP, "song_id": sid, "song_id_source": source,
              "cast": [], "config": None, "shown": [], "hidden": [],
              "unchanged": [], "other_character_actors": [],
              "level_saved": False, "applied": False,
              "warnings": warnings, "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if not sid:
        warnings.append("无法解析 song_id（设 MV_SONG_ID 或先跑 pp_config.py）；未改任何可见性")
        return _write_report_and_return(report)
    cast, path, err = cast_from_config(sid)
    report["config"] = path
    if err:
        warnings.append(err)
        return _write_report_and_return(report)
    report["cast"] = cast

    unreal.EditorLevelLibrary.load_level(MAP)
    world = unreal.EditorLevelLibrary.get_editor_world()
    actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor)
    # 出镜候选 = SkeletalMeshActor + BP_*_C（MV_Stage 里 Ada/Aera/Judge/Kellan/Taro
    # 这类 BP 角色同样会出镜，不能只按 SkeletalMeshActor 过滤）。
    castable = [a for a in actors
                if isinstance(a, unreal.SkeletalMeshActor)
                or a.get_class().get_name().startswith("BP_")]
    labels = {a.get_actor_label() for a in castable}
    matched = [name for name in cast if name in labels]
    if not matched:
        warnings.append("名单 %s 在关卡里一个都没匹配到；为避免空舞台，未改任何可见性" % cast)
        return _write_report_and_return(report)
    for name in cast:
        if name not in labels:
            warnings.append("名单项 %s 在关卡里没有对应的角色 Actor" % name)
    for a in castable:
        label = a.get_actor_label()
        want_hidden = label not in cast
        try:
            cur = bool(a.get_editor_property("bHidden"))
        except Exception as e:
            warnings.append("%s 读 bHidden 失败: %s" % (label, e))
            continue
        if cur == want_hidden:
            report["unchanged"].append(label)
            continue
        try:
            a.set_editor_property("bHidden", want_hidden)
        except Exception as e:
            warnings.append("%s 写 bHidden 失败: %s" % (label, e))
            continue
        (report["hidden"] if want_hidden else report["shown"]).append(label)

    if save and not warnings:
        report["level_saved"] = bool(unreal.EditorLevelLibrary.save_current_level())
    report["applied"] = bool(report["shown"] or report["hidden"])
    if not report["level_saved"] and not warnings:
        warnings.append("关卡未保存；MRQ 新进程读不到本次可见性")
    return _write_report_and_return(report)


def main():
    rep = apply(save=True)
    out = _write_report(rep)
    print("[STAGE_CAST] sid=%s shown=%s hidden=%s unchanged=%d saved=%s warnings=%s -> %s"
          % (rep["song_id"], rep["shown"], rep["hidden"], len(rep["unchanged"]),
             rep["level_saved"], rep["warnings"], out))


if __name__ == "__main__":
    main()
