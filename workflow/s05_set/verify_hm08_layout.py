# -*- coding: utf-8 -*-
"""验证 hm08 资产库目录结构是否符合「文件名即配置」约定。纯标准库，不启 Blender。

用法:
  python verify_hm08_layout.py --root <资产库根> --layout lab|role [--json <报告路径>]

约定:
  <spec>__<kind>__<variant>.<ext>
  spec 必须为 hm08（统一基模拓扑）
  kind: body | outfit | face | cloth | fit

硬性检查:
  1. 每个非报告文件都符合命名约定，且 spec == hm08
  2. kind 与所在子目录匹配（lab: characters/outfits/assemblies；role: body/outfit/face/cloth/_tmp）
  3. 每个 .mhclo 的 obj_file 是相对文件名，且该 .obj 与 .mhclo 同目录存在
  4. .mhclo 的 basemesh 声明为 hm08，verts 映射段非空
  5. 无孤立 .obj（没有配对 .mhclo）、无重复 spec
  6. 每个 .mhclo 声明 material 且同目录配对同名非空 .mhmat，无孤立 .mhmat
  7. .blend 非空、_tmp 是派生产物（不参与入库判定）
"""
import argparse
import json
import os
import re
import sys

SPEC = "hm08"
NAME_RE = re.compile(
    r"^(?P<spec>[A-Za-z0-9]+)__(?P<kind>body|outfit|face|cloth|fit)__(?P<variant>.+)\.(?P<ext>[A-Za-z0-9]+)$")

LAB_KIND_DIR = {"characters": {"body"}, "outfits": {"outfit", "face"},
                "assemblies": {"fit"}}
ROLE_KIND_DIR = {"body": {"body"}, "outfit": {"outfit"}, "face": {"face"},
                 "cloth": {"cloth"}, "_tmp": {"fit"}}
PAIR_EXTS = {".mhclo", ".obj", ".mhmat"}

# role/hm08/ 下同时存在两套命名体系：MPFB 的 <spec>__<kind>__<variant>.<ext>
# 与 MustardUI 换装资产库的 outfit_*.blend / wardrobe_*.json。混在一起校验会让
# 「跑过 build_wardrobe.py」必然 FAIL。这里按文件名区分：换装资产库由
# blender_workflow.py --doctor 的 wardrobe 契约独立校验，本脚本只管 MPFB 树。
WARDROBE_EXACT = {"wardrobe_manifest.json", "makehuman_system_assets_cc0.zip"}
WARDROBE_PREFIX = ("outfit_", "wardrobe_state")


def is_wardrobe_asset(rel):
    name = os.path.basename(rel)
    return name in WARDROBE_EXACT or name.startswith(WARDROBE_PREFIX)


def parse_name(name):
    m = NAME_RE.match(name)
    if not m:
        return None
    return {"spec": m.group("spec"), "kind": m.group("kind"),
            "variant": m.group("variant"), "ext": "." + m.group("ext").lower()}


def read_mhclo(path):
    info = {"basemesh": None, "obj_file": None, "material": None, "verts": 0}
    in_verts = False
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if s.startswith("basemesh "):
                info["basemesh"] = s.split(None, 1)[1].strip()
            elif s.startswith("obj_file "):
                info["obj_file"] = s.split(None, 1)[1].strip()
            elif s.startswith("material "):
                info["material"] = s.split(None, 1)[1].strip()
            elif "matches between clothes vertices" in s:
                in_verts = True
            elif in_verts:
                if s.startswith("#") or not s:
                    continue
                if s.isdigit():
                    info["verts"] += 1
                elif s.startswith("verts "):
                    continue
                else:
                    in_verts = False
    return info


def verify(root, layout):
    kind_dir = LAB_KIND_DIR if layout == "lab" else ROLE_KIND_DIR
    checks = []

    def add(level, name, detail=""):
        checks.append({"level": level, "name": name, "detail": detail})
        print("[%-4s] %-38s %s" % (level, name, detail), flush=True)

    if not os.path.isdir(root):
        add("FAIL", "root_exists", root)
        return checks
    add("PASS", "root_exists", root)

    files = []
    for dirpath, _, names in os.walk(root):
        for n in sorted(names):
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, root).replace("\\", "/")
            files.append((rel, full, os.path.dirname(rel) or "."))

    wardrobe = [(r, p, d) for r, p, d in files if is_wardrobe_asset(r)]
    assets = [(r, p, d) for r, p, d in files
              if os.path.basename(r) not in ("report.json",)
              and not is_wardrobe_asset(r)]
    if wardrobe:
        add("INFO", "wardrobe_assets",
            "%d 个换装资产库文件走 wardrobe 契约 (doctor), 不参与 MPFB 命名判定"
            % len(wardrobe))
    if not assets:
        add("FAIL", "assets_found", "目录内无 MPFB 资产文件")
        return checks

    parsed = {}
    bad = []
    for rel, full, sub in assets:
        name = os.path.basename(rel)
        meta = parse_name(name)
        if not meta:
            bad.append("命名不合规: %s" % rel)
            continue
        parsed[rel] = (meta, full, sub)
    if bad:
        add("FAIL", "naming_convention", "; ".join(bad[:6]))
    else:
        add("PASS", "naming_convention", "%d 个文件全部符合 <spec>__<kind>__<variant>.<ext>"
            % len(parsed))

    specs = sorted(set(v[0]["spec"] for v in parsed.values()))
    if specs == [SPEC]:
        add("PASS", "spec_uniform", "全部 spec=%s" % SPEC)
    else:
        add("FAIL", "spec_uniform", "出现非 %s 的 spec: %s" % (SPEC, specs))

    dir_bad = []
    for rel, (meta, _, sub) in parsed.items():
        top = sub.split("/")[0]
        allowed = kind_dir.get(top)
        if allowed is None:
            dir_bad.append("%s: 未知子目录 %s" % (rel, top))
        elif meta["kind"] not in allowed:
            dir_bad.append("%s: kind=%s 不该在 %s/" % (rel, meta["kind"], top))
    if dir_bad:
        add("FAIL", "kind_dir_match", "; ".join(dir_bad[:6]))
    else:
        add("PASS", "kind_dir_match",
            "kind 与子目录映射一致 (%s)" % layout)

    # mhclo <-> obj 配对（同名、同目录、obj_file 相对名）
    mhclo_files = {rel: (meta, full, sub) for rel, (meta, full, sub)
                   in parsed.items() if meta["ext"] == ".mhclo"}
    obj_files = {rel: (meta, full, sub) for rel, (meta, full, sub)
                 in parsed.items() if meta["ext"] == ".obj"}
    if not mhclo_files:
        add("FAIL", "mhclo_present", "没有 .mhclo 服装资产")
    else:
        pair_bad = []
        for rel, (meta, full, sub) in mhclo_files.items():
            info = read_mhclo(full)
            stem = os.path.basename(rel)[:-len(".mhclo")]
            obj_name = stem + ".obj"
            obj_path = os.path.join(os.path.dirname(full), obj_name)
            if info["basemesh"] != SPEC:
                pair_bad.append("%s: basemesh=%r 非 %s" % (rel, info["basemesh"], SPEC))
            if not info["obj_file"]:
                pair_bad.append("%s: 缺 obj_file 声明" % rel)
            elif os.path.basename(info["obj_file"]) != info["obj_file"]:
                pair_bad.append("%s: obj_file 含路径 %r" % (rel, info["obj_file"]))
            elif info["obj_file"] != obj_name:
                pair_bad.append("%s: obj_file=%s 与文件名 %s 不符"
                                % (rel, info["obj_file"], obj_name))
            if not os.path.isfile(obj_path):
                pair_bad.append("%s: 同目录缺 %s" % (rel, obj_name))
            if info["verts"] < 1:
                pair_bad.append("%s: verts 映射段为空" % rel)
            if os.path.getsize(full) < 100:
                pair_bad.append("%s: .mhclo 异常小" % rel)
        if pair_bad:
            add("FAIL", "mhclo_obj_pairing", "; ".join(pair_bad[:6]))
        else:
            add("PASS", "mhclo_obj_pairing",
                "%d 个 .mhclo 全部声明 hm08、obj_file 相对名正确、同目录配对 .obj、verts 非空"
                % len(mhclo_files))

        orphan = [rel for rel in obj_files
                  if (os.path.dirname(rel) + "/" +
                      os.path.basename(rel).replace(".obj", ".mhclo")).lstrip("/")
                  not in mhclo_files]
        if orphan:
            add("FAIL", "orphan_obj", "; ".join(orphan[:6]))
        else:
            add("PASS", "orphan_obj", "%d 个 .obj 均有配对 .mhclo" % len(obj_files))

        # mhclo <-> mhmat 三件套（material 行 + 同目录同名 .mhmat）
        mhmat_files = {rel: (meta, full, sub) for rel, (meta, full, sub)
                       in parsed.items() if meta["ext"] == ".mhmat"}
        mat_bad = []
        for rel, (meta, full, sub) in mhclo_files.items():
            info = read_mhclo(full)
            stem = os.path.basename(rel)[:-len(".mhclo")]
            mat_name = stem + ".mhmat"
            mat_path = os.path.join(os.path.dirname(full), mat_name)
            if not info["material"]:
                mat_bad.append("%s: 缺 material 声明" % rel)
            elif os.path.basename(info["material"]) != info["material"]:
                mat_bad.append("%s: material 含路径 %r" % (rel, info["material"]))
            elif info["material"] != mat_name:
                mat_bad.append("%s: material=%s 与 %s 不符"
                               % (rel, info["material"], mat_name))
            if not os.path.isfile(mat_path):
                mat_bad.append("%s: 同目录缺 %s" % (rel, mat_name))
            elif os.path.getsize(mat_path) == 0:
                mat_bad.append("%s: %s 为空" % (rel, mat_name))
        orphan_mat = [rel for rel in mhmat_files
                      if (os.path.dirname(rel) + "/" +
                          os.path.basename(rel).replace(".mhmat", ".mhclo")).lstrip("/")
                      not in mhclo_files]
        mat_bad.extend("孤立 .mhmat: %s" % rel for rel in orphan_mat)
        if mat_bad:
            add("FAIL", "mhclo_mhmat_pairing", "; ".join(mat_bad[:6]))
        else:
            add("PASS", "mhclo_mhmat_pairing",
                "%d 个 .mhclo 均声明 material 且配对同名非空 .mhmat（%d 个）"
                % (len(mhclo_files), len(mhmat_files)))

    empty = [rel for rel, (_, full, _) in parsed.items()
             if os.path.getsize(full) == 0]
    if empty:
        add("FAIL", "nonempty_files", "; ".join(empty[:6]))
    else:
        add("PASS", "nonempty_files", "所有资产文件非空")

    blends = [rel for rel, (meta, _, _) in parsed.items() if meta["ext"] == ".blend"]
    add("INFO", "blend_count", "%d 个 .blend（body/fit）" % len(blends))
    add("INFO", "layout", layout)
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--layout", choices=("lab", "role"), default="lab")
    ap.add_argument("--json", dest="json_out", default=None)
    args = ap.parse_args()
    checks = verify(os.path.abspath(args.root), args.layout)
    counts = {}
    for c in checks:
        counts[c["level"]] = counts.get(c["level"], 0) + 1
    verdict = "FAIL" if counts.get("FAIL") else "PASS"
    summary = {"root": os.path.abspath(args.root), "layout": args.layout,
               "verdict": verdict, "counts": counts, "checks": checks}
    print("VERDICT=%s %s" % (verdict, counts), flush=True)
    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
    return 1 if verdict == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
