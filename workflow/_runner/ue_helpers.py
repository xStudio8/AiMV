# -*- coding: utf-8 -*-
"""UE 阶段共享 helper: 被 >=2 个阶段调用 (单一实现, 禁止复制)。

放置规则: 步骤函数体内直接调用 (含传递依赖) 的阶段数 >=2 -> 本模块;
仅 1 个阶段 -> 留在该阶段 steps.py。
"""
import os
import sys

import unreal

from ue.report import VERDICT_PASS, VERDICT_FAIL

CHAR_DIR = "/Game/Characters/BlenderMV"
SEQ_DIR = "/Game/MV/Sequences"
PELVIS = "def-pelvis"


def log(msg):
    try:
        unreal.log("[MVSetup] %s" % msg)
    except Exception:
        pass
    print("[MVSetup] %s" % msg)


class _Holder:
    """步骤动作持有者: 支持 c.validate = ... 这种挂载写法。"""

    def __init__(self):
        pass

def _load_level(c):
    """加载步骤声明的场景; scene=None 的步骤不许加载, 场景缺失直接失败。"""
    path = c.get("scene")
    if not path:
        raise RuntimeError("步骤未声明场景 (scene=None), 不应加载关卡")
    if not unreal.EditorLevelLibrary.load_level(path):
        raise RuntimeError("场景加载失败: %s" % path)

def _use_scene_env(c):
    """子脚本在 import 时读 CHUYING_MAP, 先注入本次解析出的场景。"""
    if c.get("scene"):
        os.environ["CHUYING_MAP"] = c["scene"]

def _run_chuying_import(c):
    """同进程执行 import_chuying_mv.py (该脚本 import 时即跑 main())。"""
    _use_scene_env(c)
    chuying_dir = os.path.join(c["setup"], "workflow", "s02_model",
                               "adapters", "chuying")
    if chuying_dir not in sys.path:
        sys.path.insert(0, chuying_dir)
    try:
        import import_chuying_mv as icm
    except Exception as e:
        return VERDICT_FAIL, {"error": "无法导入 import_chuying_mv: %r" % e}
    fails = list(getattr(icm, "FAILS", []) or [])
    lines = list(getattr(icm, "LINES", []) or [])
    return (VERDICT_FAIL if fails else VERDICT_PASS), {
        "fails": fails[:8],
        "log_tail": "\n".join(lines[-40:])}

def _asset_pkg(a):
    """AssetData -> 资产包路径 (UE 5.8 的属性名不统一, 逐个兜底)。"""
    for attr in ("package_name", "object_path", "package_full_path"):
        try:
            pkg = str(getattr(a, attr))
            if pkg:
                return pkg.split(".")[0]
        except Exception:
            continue
    return None

def _mesh_for_skeleton(sk):
    """在工程里找一个骨架 == sk 的 SkeletalMesh (同目录优先)。"""
    try:
        reg = unreal.AssetRegistryHelpers.get_asset_registry()
        assets = list(reg.get_assets_by_path(CHAR_DIR, True))
    except Exception:
        return None
    best = None
    for a in assets:
        pkg = _asset_pkg(a)
        if not pkg:
            continue
        m = unreal.load_asset(pkg)
        # UE 5.8 的 AssetData.asset_class 不可靠 -> 直接用 isinstance 判类型
        if not isinstance(m, unreal.SkeletalMesh):
            continue
        try:
            if m.get_editor_property("skeleton") != sk:
                continue
        except Exception:
            continue
        if best is None:
            best = m
    return best

def _seq_anim_tracks(seq):
    """序列里所有骨骼动画轨的段 -> [(params, animation)]。"""
    out = []
    for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
        for tr in b.get_tracks():
            if not isinstance(tr, unreal.MovieSceneSkeletalAnimationTrack):
                continue
            for s in tr.get_sections():
                try:
                    params = s.get_editor_property("params")
                    out.append((params, params.get_editor_property("animation")))
                except Exception:
                    continue
    return out

def _seq_anim_skeleton(seq):
    """序列动画轨上动画的骨架 (第一个非空)。"""
    for params, anim in _seq_anim_tracks(seq):
        if anim is None:
            continue
        try:
            sk = anim.get_editor_property("skeleton")
        except Exception:
            continue
        if sk:
            return sk
    return None

def _char_comps(c):
    """返回 [(actor_name, comp, mesh_path)] —— 关卡里所有 SkeletalMeshComponent。"""
    _load_level(c)
    world = unreal.EditorLevelLibrary.get_editor_world()
    res = []
    for actor in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        for c in actor.get_components_by_class(unreal.SkeletalMeshComponent):
            mesh = c.get_editor_property("skeletal_mesh")
            res.append((actor.get_name(), c,
                        mesh.get_path_name() if mesh else None))
    return res
