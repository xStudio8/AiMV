# -*- coding: utf-8 -*-
"""ACOM 动画 -> SK_Mannequin 批量重定向。

为每个 ACOM 角色建/复用 IK Rig（10 条核心链）+ IK Retargeter（默认 op 栈 + 显式链映射），
再把该角色所有 AnimSequence 批量重定向到 /Game/Characters/Motions/Retargeted_AnimationSample/<角色>/。

运行:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript
    -script="Scripts/MV/acom/retarget_animsample_batch.py" -unattended -nopause -nullrhi -stdout
环境变量:
  ACOM_CHAR=Beta,Gamma   只跑指定角色 (默认全部)；Omega 非人形骨架自动跳过
  ACOM_LIMIT=3           每角色只重定向前 N 支 (调试)
  ACOM_CHUNK=10          每批动画数
输出: Scripts/MV/acom/_retarget_out.txt
"""
import os
import sys

# ExecCmds "py exec(open(...).read())" 执行时没有 __file__, 此时回退 MV_ACOM_DIR
try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    BASE_DIR = os.environ.get("MV_ACOM_DIR", "")
if BASE_DIR:
    sys.path.insert(0, BASE_DIR)

import unreal  # noqa: E402

import acom_common as C  # noqa: E402

L = []
import mv_log
OUT_FILE = mv_log.report_path("_retarget_out.txt")
CHUNK = int(os.environ.get("ACOM_CHUNK", "10"))
LIMIT = int(os.environ.get("ACOM_LIMIT", "0"))
ONLY = [s.strip() for s in os.environ.get("ACOM_CHAR", "").split(",") if s.strip()]


def p(msg=""):
    L.append(str(msg))
    unreal.log("[ACOM_RETARGET] %s" % msg)


def flush():
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def ensure_ikrig(cp, chains):
    rig = C.load(cp["ikrig"])
    if rig is None:
        rig = C.create_asset(cp["ikrig"], unreal.IKRigDefinition)
    if rig is None:
        p("  [err] IKRig 创建失败 %s" % cp["ikrig"])
        return None
    ctl = unreal.IKRigController.get_controller(rig)
    ctl.set_skeletal_mesh(C.load(cp["mesh"]))
    existing = [str(c.get_editor_property("chain_name")) for c in ctl.get_retarget_chains()]
    want = [c[0] for c in chains]
    if sorted(existing) != sorted(want):
        for name in existing:
            try:
                ctl.remove_retarget_chain(name)
            except Exception as e:
                p("  [warn] remove chain %s: %s" % (name, e))
        built = []
        for name, s, e in chains:
            try:
                # UE5.8 绑定层强制 4 参: goal_name 传空 = NAME_None
                ctl.add_retarget_chain(name, s, e, "")
                built.append(name)
            except Exception as err:
                p("  [warn] add chain %s (%s->%s): %s" % (name, s, e, err))
        p("  [ikrig] built chains=%s" % built)
    try:
        ctl.set_retarget_root("root")
    except Exception as e:
        p("  [warn] set_retarget_root: %s" % e)
    unreal.EditorAssetLibrary.save_asset(cp["ikrig"], only_if_is_dirty=False)
    return rig


def ensure_rtg(cp, src_rig, chains):
    rtg = C.load(cp["rtg"])
    if rtg is None:
        rtg = C.create_asset(cp["rtg"], unreal.IKRetargeter)
    if rtg is None:
        p("  [err] RTG 创建失败 %s" % cp["rtg"])
        return None
    target_ikrig = C.load(cp["target_ikrig"])
    rtg.set_editor_property("source_ik_rig_asset", src_rig)
    rtg.set_editor_property("target_ik_rig_asset", target_ikrig)
    ctl = unreal.IKRetargeterController.get_controller(rtg)
    if ctl.get_num_retarget_ops() == 0:
        ctl.add_default_ops()
    if ctl.get_num_retarget_ops() == 0:
        p("  [err] op 栈为空 (会产生静止动画)")
        return None
    bad = []
    for name, _, _ in chains:
        try:
            ctl.set_source_chain(name, name)
        except Exception as e:
            p("  [warn] set_source_chain %s: %s" % (name, e))
        try:
            got = str(ctl.get_source_chain(name))
            if got != name:
                bad.append("%s->%s" % (name, got))
        except Exception:
            pass
    p("  [rtg] ops=%d chains=%d bad=%s" % (ctl.get_num_retarget_ops(), len(chains), bad))
    if bad:
        p("  [err] 链映射未生效: %s" % bad)
        return None
    unreal.EditorAssetLibrary.save_asset(cp["rtg"], only_if_is_dirty=False)
    return rtg


def run_batch(cp, rtg, assets):
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = assets
    inputs.source_mesh = C.load(cp["mesh"])
    inputs.target_mesh = C.load(cp["target_mesh"])
    inputs.ik_retarget_asset = rtg
    inputs.target_path = cp["target_anim_dir"]
    inputs.set_editor_property("overwrite_existing_files", True)
    return list(unreal.IKRetargetBatchOperation.run_batch_retarget(inputs))


def main():
    p("ACOM retarget start | chars=%s limit=%s chunk=%d" % (ONLY or "ALL", LIMIT or "-", CHUNK))
    # AssetRegistry 未就绪时在此阶段扫描/加载会原生崩溃 (ExecCmds py exec 触发过早)
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    try:
        ar.wait_for_completion()
        p("asset registry ready")
    except Exception as e:
        p("  [warn] wait_for_completion: %s" % str(e)[:60])
        import time
        time.sleep(10.0)
    total_ok = 0
    total_static = 0
    for entry in C.CHARS:
        cp = C.char_paths(entry)
        if ONLY and cp["name"] not in ONLY:
            continue
        p("=" * 60)
        p("[%s]" % cp["name"])
        mesh = C.load(cp["mesh"])
        if mesh is None:
            p("  [err] mesh 缺失, 跳过")
            continue
        # AssetData 元数据过滤, 不逐个 load 源动画 (加载期原生崩溃规避)
        anims = []
        for ad in ar.get_assets_by_path(C.EPISODE_ROOT, recursive=True):
            if "AnimSequence" not in str(ad.asset_class_path.asset_name):
                continue
            pn = str(ad.package_name)
            if pn.rsplit("/", 1)[-1].startswith("Anim_%s_" % cp["name"]):
                anims.append(ad)
        p("  anims=%d" % len(anims))
        if not anims:
            continue
        rtg = C.load(cp["rtg"])
        if rtg is None:
            # Rig/RTG 未建时才走完整构建流程 (Beta_SG 已在 phase1 建好)
            bones = set()
            for ad in anims[:5]:
                a = C.load(str(ad.package_name))
                if a:
                    bones.update(C.bone_names_from_anim(a))
            chains, missing = C.resolve_chains(bones)
            if missing:
                p("  [skip] 非人形/缺链骨架: %s" % missing)
                continue
            src_rig = ensure_ikrig(cp, chains)
            if src_rig is None:
                continue
            rtg = ensure_rtg(cp, src_rig, chains)
            if rtg is None:
                continue
        if LIMIT:
            anims = anims[:LIMIT]
        made = []
        got = []
        for i in range(0, len(anims), CHUNK):
            batch = anims[i:i + CHUNK]
            try:
                got = run_batch(cp, rtg, batch)
                made.extend(got)
                p("  [batch %d/%d] ok=%d" % (i // CHUNK + 1,
                                             (len(anims) + CHUNK - 1) // CHUNK, len(got)))
            except Exception as e:
                p("  [err] batch %d: %s" % (i // CHUNK + 1, e))
            for a in (got or []):
                try:
                    unreal.EditorAssetLibrary.save_asset(str(a.package_name), only_if_is_dirty=False)
                except Exception:
                    pass
            flush()
            try:
                unreal.SystemLibrary.collect_garbage()
            except Exception:
                pass
        total_ok += len(made)
        # 抽查前 3 支产物，静止即判定重定向失败
        bad = 0
        for a in made[:3]:
            obj = C.load(str(a.package_name))
            tracks, moving = C.motion_stats(obj) if obj else (0, 0)
            limbs = C.bone_motion(obj, ["head", "hand_l", "hand_r", "foot_l", "foot_r"]) if obj else {}
            p("  [verify] %s tracks=%d moving=%d limbs=%s %s" % (
                a.package_name, tracks, moving, limbs, "OK" if moving else "STATIC!"))
            if not moving:
                bad += 1
        total_static += bad
        p("  made=%d static_samples=%d" % (len(made), bad))
    p("=" * 60)
    p("RESULT: retargeted=%d static_samples=%d" % (total_ok, total_static))
    p("DONE")
    flush()


main()
