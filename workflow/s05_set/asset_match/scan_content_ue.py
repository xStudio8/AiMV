# -*- coding: utf-8 -*-
"""
scan_content_ue.py  —  【A-步骤1】在 UE 编辑器 Python 内运行，扫描 /Game 资产并导出原始清单。

用法（UE Python 控制台 或 无头）:
    UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
        -script="Scripts/MV/workflow/s05_set/asset_match/scan_content_ue.py"

产物:
    Saved/MV/AssetCatalog/content_scan_raw.json   —— 供 build_catalog.py 建 DuckDB

设计:
    只读扫描，绝不修改任何资产（遵循主干 "只读来源文件" 原则）。
    类名/路径启发式打标签，标签词典见 TAG_RULES；仙侠题材可自行扩充。
    若不在 UE 环境（本地单测），自动走 mock 分支产出样例数据。
"""
import os, re, json, sys, datetime

ROOT_HINT = "/Game"
OUT_REL = "Saved/MV/AssetCatalog/content_scan_raw.json"

# 仙侠标签词典：路径/资产名关键词 -> (type, archetype, era, mood, realm)
TAG_RULES = [
    # 角色原型
    (r"metahuman|paragon|character",        "character", None,        "古风",     None,    "修仙界"),
    (r"wukong|sunwukong",                   "character", "妖族",       "古风",     "桀骜",   "修仙界"),
    (r"shinbi|wraith|sparrow|phase",        "character", "剑修",       "古风",     "清冷",   "修仙界"),
    (r"mmdmodel|toon|npr",                  "character", "风格化",     "二次元",   "灵动",   "修仙界"),
    # 场景
    (r"cave|洞|秘境|dungeon",               "scene",     None,        "古风",     "幽寂",   "修仙界"),
    (r"temple|殿|寺|shaolin",               "scene",     None,        "古风",     "庄严",   "修仙界"),
    (r"mountain|山|cliff|崖|云",            "scene",     None,        "古风",     "清远",   "修仙界"),
    (r"city|市集|village|村|inn|客栈",       "scene",     None,        "古风",     "烟火",   "凡间"),
    (r"abyss|魔|幽冥|hell|demon",           "scene",     None,        "暗黑",     "诡谲",   "魔域"),
    # 道具/特效
    (r"weapon|剑|sword|spear|法器",          "prop",      None,        "古风",     None,    None),
    (r"niagara|fx|vfx|剑气|灵光|云雾",       "vfx",       None,        None,       None,    None),
]

def _guess_tags(asset_path: str):
    p = asset_path.lower()
    atype = arch = era = mood = realm = None
    for pat, t, a, e, m, r in TAG_RULES:
        if re.search(pat, p):
            atype = atype or t
            arch = arch or a
            era = era or e
            mood = mood or m
            realm = realm or r
    return dict(type=atype or "other", archetype=arch, era=era, mood=mood, realm=realm)

def _scan_in_ue():
    import unreal  # noqa
    eal = unreal.EditorAssetLibrary
    arf = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = []
    # 用 AssetRegistry 全量列举 /Game 下的 SkeletalMesh/StaticMesh/AnimSequence/Material/MaterialInstance/World
    filter = unreal.ARFilter()
    filter.package_paths = [ROOT_HINT]
    filter.recursive_paths = True
    filter.class_names = [
        "SkeletalMesh", "StaticMesh", "AnimSequence", "AnimMontage",
        "MaterialInstanceConstant", "Material", "World", "NiagaraSystem",
        "LevelSequence",
    ]
    assets_info = arf.get_assets(filter)
    for a in assets_info:
        path = str(a.package_name)
        name = str(a.asset_name)
        cls = str(a.asset_class_path.asset_name) if a.asset_class_path else ""
        tags = _guess_tags(path + "/" + name)
        # 类 -> type 覆盖
        if cls in ("SkeletalMesh",) and tags["type"] in ("other", None):
            tags["type"] = "character"
        if cls in ("StaticMesh",) and tags["type"] in ("other", None):
            tags["type"] = "scene"
        assets.append(dict(
            id=path + "." + name, name=name, path=path, cls=cls,
            **tags
        ))
    return assets

def _mock_scan():
    sample = [
        "/Game/Characters/MetaHumans/Jianxiu_03/SK_Jianxiu_03.SK_Jianxiu_03",
        "/Game/Characters/ParagonShinbi/Meshes/SK_Shinbi.SK_Shinbi",
        "/Game/Characters/ParagonSunWukong/Meshes/SK_Wukong.SK_Wukong",
        "/Game/StaticMeshes/Cave/Cave_07.Cave_07",
        "/Game/StaticMeshes/Temple/MainHall.MainHall",
        "/Game/StaticMeshes/Mountain/CloudPeak.CloudPeak",
        "/Game/Materials/IceCave_MI.IceCave_MI",
        "/Game/Characters/Motions/Retargeted_GASP/Anim_Run.Anim_Run",
    ]
    out = []
    for s in sample:
        path, name = s.rsplit(".", 1)
        out.append(dict(id=s, name=name, path=path, cls="SkeletalMesh", **_guess_tags(s)))
    return out

def main():
    try:
        import unreal  # noqa
        assets = _scan_in_ue()
        print("[scan_content_ue] UE 模式，扫描到 %d 条" % len(assets))
    except Exception as e:
        assets = _mock_scan()
        print("[scan_content_ue] 非 UE 环境(%s)，用 mock 样例 %d 条" % (e, len(assets)))

    out = dict(
        scanned_at=datetime.datetime.now().isoformat(timespec="seconds"),
        root=ROOT_HINT,
        count=len(assets),
        assets=assets,
    )
    # 产物路径：优先 UE 项目 Saved，否则本地 Saved
    try:
        import unreal
        proj = unreal.Paths.project_saved_dir()
        out_dir = os.path.join(proj, "MV", "AssetCatalog")
    except Exception:
        out_dir = os.path.join("Saved", "MV", "AssetCatalog")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "content_scan_raw.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("[scan_content_ue] 写出: %s" % out_path)
    return out_path

if __name__ == "__main__":
    main()
