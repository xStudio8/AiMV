# -*- coding: utf-8 -*-
"""ACOM 镜头 LevelSequence 换角重绑（无头）。

把指定镜头的 LS 树复制到 /Game/MV/Sequences/AnimationSample_Remake/<shot>/，然后：
  1. 子序列段全部指向复制后的子树（不动原资产）
  2. 两个子序列里角色 spawnable 的模板网格都换成目标网格(SKM_Manny)，道具不动
  3. *_Seq_Animation 的 SkeletalAnimation 段 params.animation 换成同名重定向产物
  4. *_Seq_AnimWork 的角色 ControlRigParameterTrack 默认原样保留（表情层归档，可复用）

ControlRig 面部轨复用:
  轨道数据是「控制名 -> 控制空间通道值」，与体型无关；但必须由控制名相同的 ControlRig 重放。
  因此换体型（同角色新模型）时重建同源 Rig 即可直接复用；换角色/换 Manny 时控制名不同或无
  面部 rig，Manny 无形态键，此时用 ACOM_FACE_MODE=remove 得到纯 Manny 镜头。

运行:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript
    -script="Scripts/MV/acom/rebind_sequences.py" -unattended -nopause -nullrhi -stdout
环境变量:
  ACOM_SHOT=02_010_0040[,02_010_0005]  要重绑的镜头（默认 02_010_0040）
  ACOM_FACE_MODE=keep|remove           角色 CR 轨：keep 原样保留(默认)，remove 换网格并删角色 CR
输出: Scripts/MV/acom/_rebind_out.txt
"""
import os
import re
import sys

try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:  # ExecCmds py exec(open(...)) 场景无 __file__
    BASE_DIR = os.environ.get("MV_ACOM_DIR", "")
if BASE_DIR:
    sys.path.insert(0, BASE_DIR)

import unreal  # noqa: E402

import acom_common as C  # noqa: E402

L = []
SHOTS = [s.strip() for s in os.environ.get("ACOM_SHOT", "02_010_0040").split(",") if s.strip()]
CHAR_RE = re.compile(r"^anim_(alpha|beta|gamma|delta|omega|robot)_", re.I)
MEL = unreal.MovieSceneSequenceExtensions
MBE = unreal.MovieSceneBindingExtensions


def p(msg=""):
    L.append(str(msg))
    unreal.log("[ACOM_REBIND] %s" % msg)


def flush():
    import mv_log
    with open(mv_log.report_path("_rebind_out.txt"),
              "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def pkg_of(obj):
    return obj.get_path_name().split(".")[0]


def list_seq_packages(folder):
    out = []
    for obj_path in unreal.EditorAssetLibrary.list_assets(folder, recursive=True, include_folder=False):
        pkg = obj_path.split(".")[0]
        obj = C.load(pkg)
        if isinstance(obj, unreal.LevelSequence):
            out.append(pkg)
    return sorted(out)


def dup_asset(src_pkg, dst_pkg):
    dst_obj = "%s.%s" % (dst_pkg, dst_pkg.rsplit("/", 1)[-1])
    if unreal.EditorAssetLibrary.does_asset_exist(dst_pkg):
        unreal.EditorAssetLibrary.delete_asset(dst_obj)
    made = unreal.EditorAssetLibrary.duplicate_asset(
        "%s.%s" % (src_pkg, src_pkg.rsplit("/", 1)[-1]), dst_obj)
    return made is not None


def section_seq(sec):
    try:
        s = sec.get_sequence()
        if s:
            return s
    except Exception:
        pass
    try:
        return sec.get_editor_property("sequence")
    except Exception:
        return None


def char_of(binding_name):
    m = CHAR_RE.match(binding_name)
    if not m:
        return None
    return m.group(1).capitalize()


def char_dict():
    return {e[0]: C.char_paths(e) for e in C.CHARS}


def char_by_mesh(tpl, chars):
    """AnimWork 里的绑定名是 Beta/gamma（非 anim_ 前缀），按模板网格反查角色。"""
    if not isinstance(tpl, unreal.SkeletalMeshActor):
        return None
    try:
        comp = tpl.get_editor_property("skeletal_mesh_component")
        mesh = comp.get_editor_property("skeletal_mesh")
        name = mesh.get_name() if mesh else ""
    except Exception:
        return None
    for ch, d in chars.items():
        if d["mesh"].rsplit("/", 1)[-1] == name:
            return ch
    return None


def relink(seq, mapping):
    n = 0
    for track in MEL.get_tracks(seq):
        for sec in unreal.MovieSceneTrackExtensions.get_sections(track):
            if not isinstance(sec, unreal.MovieSceneSubSection):
                continue
            cur = section_seq(sec)
            if cur is None:
                continue
            new_pkg = mapping.get(pkg_of(cur))
            if new_pkg:
                new_seq = C.load(new_pkg)
                if new_seq:
                    try:
                        sec.set_sequence(new_seq)
                    except Exception:
                        sec.set_editor_property("sequence", new_seq)
                    n += 1
    return n


def handle_control_rig(seq, chars, mode):
    """角色 CR 轨按 mode 处理；道具的 CR 轨（门/牙刷 sculpt）原地保留。"""
    kept = removed = 0
    for binding in MEL.get_bindings(seq):
        tpl = MBE.get_object_template(binding)
        ch = char_of(MBE.get_name(binding)) or char_by_mesh(tpl, chars)
        for track in list(MBE.get_tracks(binding)):
            if not isinstance(track, unreal.MovieSceneControlRigParameterTrack):
                continue
            if ch and mode == "remove":
                MBE.remove_track(binding, track)
                removed += 1
            else:
                kept += 1
    return kept, removed


def rebind_animation(seq, chars):
    stats = {"mesh": 0, "anim": 0, "keep": []}
    for binding in MEL.get_bindings(seq):
        bname = MBE.get_name(binding)
        tpl = MBE.get_object_template(binding)
        ch = char_of(bname) or char_by_mesh(tpl, chars)
        if not ch or ch not in chars:
            continue
        if isinstance(tpl, unreal.SkeletalMeshActor):
            mesh = C.load(chars[ch]["target_mesh"])
            if mesh:
                comp = tpl.get_editor_property("skeletal_mesh_component")
                comp.set_editor_property("skeletal_mesh", mesh)
                stats["mesh"] += 1
        for track in MBE.get_tracks(binding):
            if not isinstance(track, unreal.MovieSceneSkeletalAnimationTrack):
                continue
            for sec in unreal.MovieSceneTrackExtensions.get_sections(track):
                params = sec.get_editor_property("params")
                cur = params.get_editor_property("animation")
                if cur is None:
                    stats["keep"].append("%s:null-section" % bname)
                    continue
                new_pkg = "%s/%s" % (chars[ch]["target_anim_dir"], cur.get_name())
                new_anim = C.load(new_pkg)
                if new_anim is None:
                    stats["keep"].append("%s:%s(缺失)" % (bname, cur.get_name()))
                    continue
                params.set_editor_property("animation", new_anim)
                sec.set_editor_property("params", params)
                stats["anim"] += 1
    return stats


def verify(seq, chars):
    out = []
    cr = 0
    for binding in MEL.get_bindings(seq):
        bname = MBE.get_name(binding)
        ch = char_of(bname)
        tpl = MBE.get_object_template(binding)
        mesh = ""
        if isinstance(tpl, unreal.SkeletalMeshActor):
            m = tpl.get_editor_property("skeletal_mesh_component").get_editor_property("skeletal_mesh")
            mesh = m.get_name() if m else "None"
        anims = []
        for track in MBE.get_tracks(binding):
            if isinstance(track, unreal.MovieSceneControlRigParameterTrack):
                cr += 1
            if isinstance(track, unreal.MovieSceneSkeletalAnimationTrack):
                for sec in unreal.MovieSceneTrackExtensions.get_sections(track):
                    pr = sec.get_editor_property("params")
                    a = pr.get_editor_property("animation")
                    anims.append(a.get_path_name() if a else "None")
        out.append("    %-42s ch=%-6s mesh=%-12s anims=%s" % (bname, ch or "-", mesh or "-", anims))
    return out, cr


def main():
    chars = char_dict()
    face_mode = os.environ.get("ACOM_FACE_MODE", "keep").strip().lower()
    p("ACOM rebind | shots=%s face_mode=%s" % (SHOTS, face_mode))
    for shot in SHOTS:
        src = "%s/%s" % (C.EPISODE_ROOT, shot)
        dst = "%s/%s" % (C.TARGET_SEQ_ROOT, shot)
        p("=" * 60)
        p("[%s] %s -> %s" % (shot, src, dst))
        pkgs = list_seq_packages(src)
        p("  sequences=%d" % len(pkgs))
        mapping = {}
        ok = True
        for sp in pkgs:
            rel = sp[len(src):].lstrip("/")
            dp = "%s/%s" % (dst, rel)
            if dup_asset(sp, dp):
                mapping[sp] = dp
            else:
                p("  [err] duplicate 失败: %s" % sp)
                ok = False
        if not ok:
            continue
        p("  duplicated=%d" % len(mapping))
        for sp, dp in mapping.items():
            rel = sp[len(src):].lstrip("/")
            seq = C.load(dp)
            relinked = relink(seq, mapping)
            stats = {"mesh": 0, "anim": 0, "keep": []}
            cr = (0, 0)
            if dp.endswith("_Seq_Animation"):
                stats = rebind_animation(seq, chars)
            elif dp.endswith("_Seq_AnimWork") and face_mode == "remove":
                # 先按原网格认角色再换网格，否则 char_by_mesh 认不出 Beta/gamma
                cr = handle_control_rig(seq, chars, face_mode)
                stats = rebind_animation(seq, chars)
            unreal.EditorAssetLibrary.save_asset(dp, only_if_is_dirty=False)
            p("  %-46s relinked=%d mesh=%d anim=%d cr_kept=%d cr_removed=%d keep=%s" % (
                rel, relinked, stats["mesh"], stats["anim"], cr[0], cr[1], stats["keep"]))
            flush()
        # 回读
        anim_pkg = None
        for sp, dp in mapping.items():
            if dp.endswith("_Seq_Animation"):
                anim_pkg = dp
        if anim_pkg:
            seq = C.load(anim_pkg)
            lines, cr = verify(seq, chars)
            p("  [verify] %s control_rig_tracks=%d" % (anim_pkg, cr))
            for ln in lines:
                p(ln)
        root = C.load(dst + "/%s_Seq" % shot)
        if root:
            subs = []
            cr_root = 0
            for track in MEL.get_tracks(root):
                if isinstance(track, unreal.MovieSceneControlRigParameterTrack):
                    cr_root += 1
                for sec in unreal.MovieSceneTrackExtensions.get_sections(track):
                    if isinstance(sec, unreal.MovieSceneSubSection):
                        s = section_seq(sec)
                        subs.append((pkg_of(s) if s else "None", sec.is_active()))
            p("  [verify] root sub-sections (%d):" % len(subs))
            for s, act in subs:
                p("    %s active=%-5s %s" % ("REMAKE" if s.startswith(dst) else "ORIG  ", act, s))
            p("  [verify] root control_rig_tracks=%d" % cr_root)
        for sp, dp in mapping.items():
            if dp.endswith("_Seq_AnimWork"):
                w = C.load(dp)
                p("  [verify] %s" % dp)
                for b in MEL.get_bindings(w):
                    tpl = MBE.get_object_template(b)
                    mesh = "-"
                    if isinstance(tpl, unreal.SkeletalMeshActor):
                        m = tpl.get_editor_property("skeletal_mesh_component").get_editor_property("skeletal_mesh")
                        mesh = m.get_name() if m else "None"
                    n = sum(1 for t in MBE.get_tracks(b)
                            if isinstance(t, unreal.MovieSceneControlRigParameterTrack))
                    p("    %-34s mesh=%-12s cr=%d" % (MBE.get_name(b), mesh, n))
    p("DONE")
    flush()


main()
