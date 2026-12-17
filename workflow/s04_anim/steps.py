# -*- coding: utf-8 -*-
"""s04 角色动画: C2 骨架与动画一致性。"""
import json
import os

import unreal

from workflow._runner.core import step
from workflow._runner.ue_helpers import (
    CHAR_DIR, _Holder, _asset_pkg, _char_comps, _seq_anim_tracks)
from ue.report import VERDICT_PASS, VERDICT_FAIL


def _seq_default(ctx):
    """anim_seq.json 的 seq 优先；缺失时用非空 MV_SEQ，不跨歌曲回退。"""
    args = (ctx.get("args") or {}) if hasattr(ctx, "get") else {}
    song = args.get("song") or os.environ.get("MV_SONG_ID", "mv_001_neon")
    reason = ""
    try:
        from contract.paths import song_config_file
        with open(song_config_file(song, "anim_seq"), encoding="utf-8") as f:
            p = (json.load(f) or {}).get("seq")
        if p:
            return p, {"source": "config:%s/anim_seq.json" % song}
        reason = "anim_seq.json 无 seq 字段"
    except Exception as e:
        reason = repr(e)[:80]
    env_seq = (os.environ.get("MV_SEQ") or "").strip()
    if env_seq:
        return env_seq, {"source": "env:MV_SEQ", "reason": reason}
    return None, {
        "source": "missing",
        "reason": reason,
        "hint": "在 config/%s/anim_seq.json 写 seq，或设置 MV_SEQ" % song,
    }


def _rig_report_warn(ctx):
    """rig_report.json 首版软消费：passed=false 或有 issues 时给 WARN（不 FAIL）。"""
    try:
        args = (ctx.get("args") or {}) if hasattr(ctx, "get") else {}
        song = args.get("song") or os.environ.get("MV_SONG_ID", "mv_001_neon")
        from contract.paths import song_config_file
        with open(song_config_file(song, "rig_report"), encoding="utf-8") as f:
            rig = json.load(f) or {}
        if rig.get("passed") is False or rig.get("issues"):
            return "rig_report: passed=%s issues=%s" % (
                rig.get("passed"), list(rig.get("issues") or [])[:3])
    except Exception:
        pass
    return ""


def _anim_for_skeleton(skel, like=None):
    """工程里绑定该骨架的 AnimSequence (优先同名)。"""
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
        obj = unreal.load_asset(pkg)
        if not isinstance(obj, unreal.AnimSequence):
            continue
        try:
            if obj.get_editor_property("skeleton") != skel:
                continue
        except Exception:
            continue
        if like and like.lower() in pkg.lower():
            return obj
        if best is None:
            best = obj
    return best

def _import_anim_bound(fbx, dest_dir, name, skel):
    """按指定骨架导入动画 (产出单条命名资产; FBXIT_ANIMATION 真名坑见 AGENTS.md)。"""
    unreal.EditorAssetLibrary.make_directory(dest_dir)
    task = unreal.AssetImportTask()
    task.filename = fbx
    task.destination_path = dest_dir
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = True
    ui = unreal.FbxImportUI()
    for k, v in (("import_mesh", False), ("import_animations", True),
                 ("import_materials", False), ("import_textures", False),
                 ("automated_import_should_detect_type", False)):
        try:
            ui.set_editor_property(k, v)
        except Exception:
            pass
    mt = next((n for n in dir(unreal.FBXImportType) if "ANIM" in n.upper()), None)
    if mt:
        try:
            ui.set_editor_property("mesh_type_to_import",
                                    getattr(unreal.FBXImportType, mt))
        except Exception:
            pass
    try:
        ui.set_editor_property("skeleton", skel)
    except Exception:
        pass
    task.options = ui
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    unreal.SystemLibrary.collect_garbage()
    return unreal.load_asset("%s/%s" % (dest_dir, name))

@step("C2", "骨架与动画一致性", "动画轨绑定的骨架是否与模型骨架一致", scene="chuying")
def c2_rig_anim(ctx):
    c = _Holder()
    def validate(c):
        seq_path = c["args"].get("seq")
        seq_src = {"source": "args"} if seq_path else None
        if not seq_path:
            seq_path, seq_src = _seq_default(c)
        if not seq_path:
            return VERDICT_FAIL, {
                "error": "无法解析动画序列路径",
                "seq_source": seq_src,
                "hint": (seq_src or {}).get("hint", ""),
            }
        seq = unreal.load_asset(seq_path)
        if seq is None:
            return VERDICT_FAIL, {"error": "序列不存在: %s" % seq_path}
        anim_skel = None
        anim_name = None
        has_anim = False
        for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
            for t in b.get_tracks():
                if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
                    has_anim = True
                    for s in t.get_sections():
                        try:
                            a = s.get_editor_property("params").get_editor_property("animation")
                        except Exception:
                            a = None
                        if a:
                            anim_name = a.get_path_name()
                            try:
                                anim_skel = a.get_editor_property("skeleton").get_path_name()
                            except Exception:
                                anim_skel = None
        mesh_skel = None
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh_skel = comp.get_editor_property("skeletal_mesh") \
                    .get_editor_property("skeleton").get_path_name()
                break
            except Exception:
                continue
        ok = bool(has_anim and anim_skel and mesh_skel and anim_skel == mesh_skel)
        payload = {
            "sequence": seq_path, "has_anim_track": has_anim,
            "anim": anim_name, "anim_skeleton": anim_skel,
            "mesh_skeleton": mesh_skel, "seq_source": seq_src}
        rig_warn = _rig_report_warn(c)
        if rig_warn:
            payload["rig_report_warn"] = rig_warn
        return (VERDICT_PASS if ok else VERDICT_FAIL), payload

    def inspect(c):
        rows = []
        for name, comp, mesh_path in _char_comps(c):
            row = {"actor": name}
            try:
                mesh = comp.get_editor_property("skeletal_mesh")
                sk = mesh.get_editor_property("skeleton")
                row["skeleton"] = sk.get_path_name()
                row["bones"] = len(list(sk.get_editor_property("bone_tree")))
            except Exception as e:
                row["err"] = repr(e)[:120]
                rows.append(row)
                continue
            # reference_skeleton 在 UE 5.8 不可读 -> 单独兜住, 不冲掉整行
            try:
                row["ref_skeleton_type"] = str(
                    sk.get_editor_property("reference_skeleton"))[:60]
            except Exception as e:
                row["ref_skeleton_type"] = "N/A (%s)" % repr(e)[:40]
            rows.append(row)
        return VERDICT_PASS, {"actors": rows}

    def correct(c):
        """校正: 把序列动画轨改指**已存在**且绑定模型骨架的动画。

        旧实现缺 correct 动作 (只能报"不支持")。找不到可用的同骨架动画 ->
        FAIL 并指明要走 fix (重导), 不做假绑定。
        """
        seq_path = c["args"].get("seq")
        seq_src = {"source": "args"} if seq_path else None
        if not seq_path:
            seq_path, seq_src = _seq_default(c)
        if not seq_path:
            return VERDICT_FAIL, {
                "error": "无法解析动画序列路径",
                "seq_source": seq_src,
                "hint": (seq_src or {}).get("hint", ""),
            }
        seq = unreal.load_asset(seq_path)
        if seq is None:
            return VERDICT_FAIL, {"error": "序列不存在: %s" % seq_path}
        # 目标骨架 = **模型骨架** (不变量 anim_skel == mesh_skel);
        # 拿序列自己的动画骨架当目标会自我循环, 等于没校验
        skel = None
        for name, comp, mesh_path in _char_comps(c):
            try:
                skel = comp.get_editor_property("skeletal_mesh") \
                    .get_editor_property("skeleton")
                break
            except Exception:
                continue
        if skel is None:
            return VERDICT_FAIL, {"error": "找不到模型骨架, 无从校正"}
        changed, pending = [], []
        for params, anim in _seq_anim_tracks(seq):
            if anim is None:
                pending.append("(空引用)")
                continue
            try:
                if anim.get_editor_property("skeleton") == skel:
                    continue
            except Exception:
                continue
            like = str(anim.get_path_name()).split("/")[-1].split(".")[0]
            cand = _anim_for_skeleton(skel, like)
            if cand is None:
                pending.append(like)
                continue
            params.set_editor_property("animation", cand)
            changed.append("%s -> %s" % (like, cand.get_path_name()))
        if changed:
            unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
        if pending:
            return VERDICT_FAIL, {"corrected": changed, "pending": pending,
                                  "error": "缺少绑定该骨架的动画, 需跑 fix 重导"}
        return VERDICT_PASS, {"corrected": changed,
                              "skeleton": skel.get_path_name(),
                              "seq_source": seq_src}

    def fix(c):
        """修复: 从 FBX 重导动画绑定模型骨架, 再把序列动画轨指过去。

        旧实现是假动作 (把 animation 置 None 再赋回同一个动画, 骨架绑定并未改变),
        却报 "rebound" —— 现改为真的重导 + 重指。
        """
        seq_path = c["args"].get("seq")
        seq_src = {"source": "args"} if seq_path else None
        if not seq_path:
            seq_path, seq_src = _seq_default(c)
        if not seq_path:
            return VERDICT_FAIL, {
                "error": "无法解析动画序列路径",
                "seq_source": seq_src,
                "hint": (seq_src or {}).get("hint", ""),
            }
        seq = unreal.load_asset(seq_path)
        if seq is None:
            return VERDICT_FAIL, {"error": "序列不存在: %s" % seq_path}
        mesh_skel = None
        mesh_pkg = ""
        for name, comp, mesh_path in _char_comps(c):
            try:
                mesh_skel = comp.get_editor_property("skeletal_mesh") \
                    .get_editor_property("skeleton")
                mesh_pkg = (mesh_path or "").split(".")[0]
                break
            except Exception:
                continue
        if mesh_skel is None:
            return VERDICT_FAIL, {"error": "找不到模型骨架"}
        tracks = _seq_anim_tracks(seq)
        if not tracks:
            return VERDICT_FAIL, {"error": "序列里没有骨骼动画轨"}
        wrong = []
        for params, anim in tracks:
            try:
                if anim is None or anim.get_editor_property("skeleton") != mesh_skel:
                    wrong.append(anim.get_path_name() if anim else "(空)")
            except Exception:
                wrong.append("(读取失败)")
        if not wrong:
            return VERDICT_PASS, {"note": "动画骨架已一致, 无需重导"}

        fbx = c["args"].get("anim-fbx") or ""
        fbx_src = "args" if fbx else ""
        if not fbx:
            try:
                from contract.paths import song_config_file
                song = c["args"].get("song") or os.environ.get("MV_SONG_ID", "mv_001_neon")
                with open(song_config_file(song, "anim_seq"), encoding="utf-8") as f:
                    fbx = (json.load(f) or {}).get("anim_fbx") or ""
                fbx_src = "config:%s/anim_seq.json" % song
            except Exception:
                fbx = ""
        if fbx and not os.path.isabs(fbx):
            fbx = os.path.join(c["root"], fbx)
        if not fbx:
            return VERDICT_FAIL, {
                "error": "缺少 anim-fbx；在 anim_seq.json 写 anim_fbx 或传 --anim-fbx",
                "seq_source": seq_src,
            }
        if not os.path.isfile(fbx):
            return VERDICT_FAIL, {"error": "舞蹈 FBX 不存在: %s" % fbx,
                                  "fbx_source": fbx_src, "seq_source": seq_src}
        dest_dir = c["args"].get("anim-dir") or (
            mesh_pkg.rsplit("/", 1)[0] + "/Animations"
            if mesh_pkg and "/" in mesh_pkg else "")
        if not dest_dir:
            return VERDICT_FAIL, {"error": "找不到模型网格目录, 请传 --anim-dir",
                                  "seq_source": seq_src}
        name = c["args"].get("anim-name") or \
            os.path.splitext(os.path.basename(fbx))[0]
        new_anim = _import_anim_bound(fbx, dest_dir, name, mesh_skel)
        if new_anim is None:
            return VERDICT_FAIL, {"error": "动画重导失败: %s" % fbx}
        rebound = []
        for params, anim in tracks:
            params.set_editor_property("animation", new_anim)
            rebound.append(str(new_anim.get_path_name()))
        unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
        return VERDICT_PASS, {"rebound": rebound[:4],
                              "was_wrong": wrong[:4],
                              "skeleton": mesh_skel.get_path_name(),
                              "new_anim": str(new_anim.get_path_name()),
                              "seq_source": seq_src}

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c
