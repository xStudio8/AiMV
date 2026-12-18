#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
usd_export.py — 把两阶段契约落成 OpenUSD 分层（非破坏性叠加）。

三层结构（每集一套）：
  {ep}_layer1_parsing.usd   解析层：锁死的契约真源（镜头/焦段/时长/角色/状态），只读
  {ep}_layer2_render.usd    渲染层：引擎侧覆盖（后处理/相机预设/资产绑定/实际位姿），可反复写
  {ep}.usda                 顶层：subLayers 合成 [render 强 > parsing 弱]，USD 原生合成语义

为什么用 USD 而非纯 JSON：
  - 非破坏分层：解析层定稿后不动，渲染层所有调整都进 layer2，互不覆盖
  - 强于弱：同一 prim，render 层的值自动覆盖 parsing 层，天然支持"渲染覆盖契约"
  - 生态：UE / Blender / Maya / Houdini 都能直接读 USD

运行：
  python3 usd_export.py                # 导出全部集
  python3 usd_export.py --only sr001_ep01
依赖：pip install usd-core（离线无 pxr 时自动降级为写出 .usda 文本骨架）
"""
import os, sys, json, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "usd")
HAS_USD = True
try:
    from pxr import Usd, UsdGeom, Sdf, Gf
except Exception:
    HAS_USD = False


def load_json(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return json.load(f)


def get_episodes():
    """遍历全部剧的全部集——走 core.iter_episodes（季层优先，无季层回退内联）。
    产出 (series_meta, ep_meta, episode_dict)；ep_meta 带 season_id/season_no 归属。"""
    ws = load_json("workspace.json")
    eps = []
    for s in ws["series_index"]:
        sp = s["path"]
        series = load_json(sp)
        base = os.path.dirname(sp)
        # sp 已是相对 ROOT 的路径(如 series/sr001/series.json)，base 即相对 ROOT 的目录，
        # iter_episodes 内部据此定位 season.json，切勿再对绝对 ROOT 求 relpath(会算错致降级)
        for e in core.iter_episodes(series, sp):
            erel = e.get("path") or f"episodes/ep{e['ep']:02d}/episode.json"
            try:
                ed = load_json(os.path.join(base, erel))
            except Exception:
                continue
            eps.append((s, e, ed))
    return eps


FOCAL_TO_FOV = lambda mm: 2 * abs(__import__("math").atan(36.0 / (2.0 * mm))) * 57.2958


def build_parsing_layer(stage, ed):
    """解析层：契约真源。只写'是什么'，不写'怎么渲染'。"""
    stage.SetMetadata("customLayerData", {"tier": "parsing", "editable": False,
                                           "manifest_hash": ed.get("manifest_hash", "")})
    root = stage.DefinePrim("/Series", "Xform")
    ep = stage.DefinePrim(f"/Series/{ed['episode_id']}", "Xform")
    ep.SetMetadata("comment", f"ep={ed.get('ep')} title={ed.get('title','')}")
    # 连续性状态作为契约属性
    cont = ed.get("continuity_state", {})
    ep.CreateAttribute("continuity:inherited", Sdf.ValueTypeNames.String).Set(
        json.dumps(cont.get("inherited", {}), ensure_ascii=False))
    ep.CreateAttribute("continuity:outgoing", Sdf.ValueTypeNames.String).Set(
        json.dumps(cont.get("outgoing", {}), ensure_ascii=False))

    for sc in ed.get("scenes", []):
        sp = stage.DefinePrim(f"{ep.GetPath()}/{sc['scene_id']}", "Xform")
        sp.CreateAttribute("location", Sdf.ValueTypeNames.String).Set(sc.get("location", ""))
        sp.CreateAttribute("time", Sdf.ValueTypeNames.String).Set(sc.get("time", ""))
        for sh in sc.get("shots", []):
            cam = sh.get("camera", {})
            cp = stage.DefinePrim(f"{sp.GetPath()}/{sh['shot_id']}", "Camera")
            c = UsdGeom.Camera(cp)
            fmm = cam.get("focal_mm", 50)
            c.CreateFocalLengthAttr().Set(fmm)
            c.CreateHorizontalApertureAttr().Set(36.0)
            cp.CreateAttribute("shot:camera_type", Sdf.ValueTypeNames.String).Set(cam.get("type", ""))
            cp.CreateAttribute("shot:move", Sdf.ValueTypeNames.String).Set(cam.get("move", ""))
            cp.CreateAttribute("shot:duration_sec", Sdf.ValueTypeNames.Float).Set(float(sh.get("duration_sec", 0)))
            cp.CreateAttribute("shot:characters", Sdf.ValueTypeNames.StringArray).Set(sh.get("characters", []))
            cp.CreateAttribute("shot:action_id", Sdf.ValueTypeNames.String).Set(sh.get("action_id", "") or "")
            cp.CreateAttribute("shot:hash", Sdf.ValueTypeNames.String).Set(sh.get("hash", ""))


def build_render_layer(stage, ed, style_profile, ws_defaults):
    """渲染层：引擎侧覆盖。只写'怎么渲染'，不碰契约字段。后处理/相机预设/资产路径。"""
    stage.SetMetadata("customLayerData", {"tier": "render", "editable": True,
                                           "backend": style_profile.get("backend", "ue5")})
    ep_path = f"/Series/{ed['episode_id']}"
    # 渲染层不重建结构，只覆盖/追加属性（USD 合成时强于解析层）
    prof = style_profile
    for sc in ed.get("scenes", []):
        for sh in sc.get("shots", []):
            cp = stage.OverridePrim(f"{ep_path}/{sc['scene_id']}/{sh['shot_id']}")
            cp.CreateAttribute("render:focal_mm_actual", Sdf.ValueTypeNames.Float).Set(
                float(sh.get("camera", {}).get("focal_mm", 50)))
            cp.CreateAttribute("render:fov", Sdf.ValueTypeNames.Float).Set(
                FOCAL_TO_FOV(sh.get("camera", {}).get("focal_mm", 50)))
            cp.CreateAttribute("render:tonemap", Sdf.ValueTypeNames.String).Set(prof.get("tonemap", "film"))
            cp.CreateAttribute("render:motion_blur", Sdf.ValueTypeNames.Bool).Set(bool(prof.get("motion_blur", False)))
            cp.CreateAttribute("render:resolution", Sdf.ValueTypeNames.String).Set(prof.get("resolution", ""))
            cp.CreateAttribute("render:fps", Sdf.ValueTypeNames.Int).Set(int(ed.get("fps", prof.get("fps", 24))))
            # 资产绑定占位（渲染层才有的引用）
            cp.GetReferences().AddReference("", "") if False else None


def write_top_usda(ep_id, layer1, layer2):
    """顶层：用 Sdf API 建 subLayers（render 强 > parsing 弱），避免手写 usda 语法坑。
    返回写出的文件路径（.usd 二进制，SDK 保证可打开）。"""
    rel1 = os.path.relpath(layer1, OUT).replace("\\", "/")
    rel2 = os.path.relpath(layer2, OUT).replace("\\", "/")
    if HAS_USD:
        top_path = os.path.join(OUT, f"{ep_id}.usd")
        layer = Sdf.Layer.CreateNew(top_path)
        # subLayers：先弱后强，USD 合成时列表靠后更强 -> render 放后
        layer.subLayerPaths = [rel1, rel2]
        layer.Save()
        # 附一份可读的 .usda 说明（不参与合成，仅文档）
        with open(os.path.join(OUT, f"{ep_id}_说明.txt"), "w", encoding="utf-8") as f:
            f.write(f"合成顺序: {rel1}(解析层,弱) <- {rel2}(渲染层,强)\n"
                    f"打开 {ep_id}.usd 即得最终场景。改渲染只动 layer2，契约 layer1 永不污染。\n")
        return top_path
    # 降级：无 SDK 时写文本骨架
    top = os.path.join(OUT, f"{ep_id}.usda")
    with open(top, "w", encoding="utf-8") as f:
        f.write(f'#usda 1.0\n(\n    subLayers = [ @{rel2}@, @{rel1}@ ]\n)\n')
    return top


def export_episode(s, e, ed):
    ws = load_json("workspace.json")
    pid = ed["episode_id"]
    os.makedirs(OUT, exist_ok=True)
    l1 = os.path.join(OUT, f"{pid}_layer1_parsing.usd")
    l2 = os.path.join(OUT, f"{pid}_layer2_render.usd")
    prof = ws.get("style_profiles", {}).get(s.get("style_profile", ""), {})
    if HAS_USD:
        # 解析层
        s1 = Usd.Stage.CreateNew(l1)
        build_parsing_layer(s1, ed); s1.GetRootLayer().Save()
        # 渲染层
        s2 = Usd.Stage.CreateNew(l2)
        build_render_layer(s2, ed, prof, ws.get("defaults", {})); s2.GetRootLayer().Save()
        # 顶层合成（Sdf API 建 subLayers，SDK 保证可打开）
        top = write_top_usda(pid, l1, l2)
        # 校验：打开顶层，确认合成后能读到契约+覆盖属性
        comp = Usd.Stage.Open(top)
        n_cam = len([p for p in comp.Traverse() if p.IsA(UsdGeom.Camera)])
        ok_hash = comp.GetPrimAtPath(f"/Series/{pid}").GetAttribute("continuity:outgoing").IsValid()
        ok_render = False
        for p in comp.Traverse():
            if p.IsA(UsdGeom.Camera) and p.GetAttribute("render:tonemap").IsValid():
                ok_render = True; break
        return {"episode": pid, "cameras": n_cam, "parsing_ok": ok_hash,
                "render_override_ok": ok_render, "top": top}
    else:
        # 降级：仅写文本骨架
        top = write_top_usda(pid, l1, l2)
        return {"episode": pid, "degraded": True, "top": top}


def main(only=None):
    eps = get_episodes()
    results = []
    for s, e, ed in eps:
        pid = ed["episode_id"]
        if only and not pid.startswith(only):
            continue
        results.append(export_episode(s, e, ed))
    print("=" * 56)
    print(f"OpenUSD 分层导出  (USD SDK: {'可用' if HAS_USD else '降级'})")
    print("=" * 56)
    for r in results:
        if r.get("degraded"):
            print(f"  {r['episode']}: 降级(无pxr) 顶层->{r['top']}")
        else:
            print(f"  {r['episode']}: cameras={r['cameras']} 契约可读={r['parsing_ok']} "
                  f"渲染覆盖可读={r['render_override_ok']}")
            print(f"      顶层合成: {r['top']}")
    if HAS_USD:
        print("\n分层：layer1_parsing.usd(契约,只读) < layer2_render.usd(覆盖,可写) → .usda(合成)")
        print("UE/Blender 直接打开顶层 .usda 即得最终场景；改渲染只动 layer2，契约永不污染。")
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    a = ap.parse_args()
    main(only=a.only)
