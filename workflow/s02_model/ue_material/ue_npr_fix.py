# -*- coding: utf-8 -*-
r"""NPR 角色目录：修渲染错误 + SourMiku 双套收口（保留既有着色模型，不动 toon .usf）。

对应开发方案 T9 + 统一方案 §2.6 的第 1/2 项（只做用户确认的低风险部分）：
1. lanruo_MB 四个材质槽全是 WorldGridMaterial（灰白模）→ 指向 FBX 同名实例（脸/眼眶/hair/p，均带完整贴图）。
2. SourMiku_Model 18 槽指向旧套 SourMiku-*（FBXLegacyPhong 导入残留）→ 指向项目既定新套 MI_SourMiku-*（M_ChuyingPBR，命名合规）。
改前把两个网格 .uasset 备份到 Scripts/_Bak/NPRFix_<时间戳>/；幂等，重复执行不重复写。

运行（编辑器内，工程根）：
    exec(open(r'Scripts/MV/workflow/s02_model/ue_material/ue_npr_fix.py', encoding='utf-8').read())
"""
import datetime
import json
import os
import shutil

from contract.paths import CONTENT, PROJECT, SAVED_MV

import unreal

ROOT = "/Game/Characters/NPR"
BAK = os.path.join(SAVED_MV, "_Bak")
LOG = os.path.join(SAVED_MV, "Log", "s02_model", "npr_fix_report.json")

MB_PATH = ROOT + "/MBTest/lanruo_MB"
SOUR_MIKU_PATH = ROOT + "/SourMiku/SourMiku_Model"
SM_NEW = ROOT + "/SourMiku/Materials"

# lanruo_MB 槽名 → 同名 FBX 实例（均带 Diffuse/Normal/Spec 等完整贴图）
MB_MAP = {"脸": "FBX_000_脸", "眼眶": "FBX_001_眼眶",
          "hair": "FBX_002_hair", "p": "FBX_003_p"}

eal = unreal.EditorAssetLibrary
R = {"backup": [], "fixes": [], "warnings": []}


def log(m):
    unreal.log("[NPRFIX] " + str(m))


def backup_asset(asset_path):
    rel = asset_path[len("/Game/"):].replace("/", os.sep)
    src = os.path.join(CONTENT, rel + ".uasset")
    if not os.path.isfile(src):
        R["warnings"].append("backup source missing: " + src)
        return
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dst_dir = os.path.join(BAK, "NPRFix_" + stamp)
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, os.path.basename(src))
    shutil.copy2(src, dst)
    R["backup"].append({"src": src, "dst": dst})


def find_asset_by_name(name, root=ROOT):
    for p in eal.list_assets(root, recursive=True):
        if p.split("/")[-1].split(".")[0] == name:
            return p
    return None


def get_slots(mesh):
    return list(mesh.get_editor_property("materials"))


def set_slots(mesh, mats):
    mesh.set_editor_property("materials", mats)


def apply(mesh, mapping, label):
    mats = get_slots(mesh)
    changed = 0
    for i, sm in enumerate(mats):
        slot = str(sm.get_editor_property("material_slot_name"))
        target_name = mapping.get(slot)
        if not target_name:
            continue
        target = eal.load_asset(target_name)
        if target is None:
            R["warnings"].append("%s slot %s -> missing %s" % (label, slot, target_name))
            continue
        cur = sm.get_editor_property("material_interface")
        cur_path = cur.get_path_name() if cur else "None"
        want_path = target.get_path_name()
        if cur_path == want_path:
            continue
        sm.set_editor_property("material_interface", target)
        mats[i] = sm
        changed += 1
        R["fixes"].append({"mesh": label, "slot": slot, "from": cur_path, "to": want_path})
    if changed:
        set_slots(mesh, mats)
        eal.save_loaded_asset(mesh)
        log("%s: changed %d slots" % (label, changed))
    else:
        log("%s: no change (already fixed)" % label)


def main():
    # 先备份两个网格
    for p in (MB_PATH, SOUR_MIKU_PATH):
        backup_asset(p)

    # 1) lanruo_MB：槽名 → FBX 同名实例
    mb = eal.load_asset(MB_PATH)
    if mb:
        resolved = {}
        for slot, name in MB_MAP.items():
            p = find_asset_by_name(name)
            if p:
                resolved[slot] = p
            else:
                R["warnings"].append("FBX material not found: " + name)
        apply(mb, resolved, "lanruo_MB")
    else:
        R["warnings"].append("mesh missing: " + MB_PATH)

    # 2) SourMiku：旧套 SourMiku-* → 新套 MI_SourMiku-*
    sm = eal.load_asset(SOUR_MIKU_PATH)
    if sm:
        mapping = {}
        for smat in get_slots(sm):
            cur = smat.get_editor_property("material_interface")
            slot = str(smat.get_editor_property("material_slot_name"))
            if not cur:
                continue
            old = cur.get_name()
            if old.startswith("SourMiku-") and not old.startswith("MI_"):
                new_name = "MI_" + old
                mapping[slot] = SM_NEW + "/" + new_name
        apply(sm, mapping, "SourMiku_Model")
    else:
        R["warnings"].append("mesh missing: " + SOUR_MIKU_PATH)

    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump(R, f, indent=2, ensure_ascii=False)
    log("DONE fixes=%d warnings=%d report=%s" % (len(R["fixes"]), len(R["warnings"]), LOG))


main()
