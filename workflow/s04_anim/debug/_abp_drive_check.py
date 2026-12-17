# -*- coding: utf-8 -*-
"""数据级目检: ABP_Post 能否驱动 Blender-FBX 版 LanRuo。
判定链: ABP 目标骨架 == 网格骨架? (不匹配 => ABP 无法驱动该网格)
        网格骨架骨名 vs 舞蹈动画骨名 (同名骨可直接驱动, 无需 ABP)
结果写 _abp_drive_check_out.txt"""
import io
import unreal
import time

OUT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
    "..", "..", "..", "..", "..", "Saved", "MV", "Log",
    time.strftime("%Y%m%d"), "s04_anim", "_abp_drive_check_out.txt"))
L = []


def p(m):
    L.append(str(m))
    try:
        unreal.log(m)
    except Exception:
        pass


def flush():
    try:
        with io.open(OUT, "w", encoding="utf-8") as f:
            f.write("\n".join(L))
    except Exception:
        pass


MESH = "/Game/Characters/NPR/LanRuo/lanruo_Apose"
ABP = "/Game/Characters/NPR/ABP_Post_lanruo_Apose"
VRM_MESH = "/Game/MMDModels/lanruo_Apose/Model/lanruo_Apose"
DANCE = "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F"


def skel_path(obj):
    try:
        s = obj.get_editor_property("skeleton")
        return s.get_path_name() if s else None
    except Exception:
        return None


# 1. 网格与骨架
mesh = unreal.load_asset(MESH)
mesh_skel = skel_path(mesh) if mesh else None
p("[mesh] %s" % MESH)
p("[mesh] skeleton=%s" % mesh_skel)

# 2. ABP 编译目标骨架
abp = unreal.load_asset(ABP)
abp_skel = None
if abp:
    for attr in ("target_skeleton", "TargetSkeleton", "skeleton"):
        try:
            v = abp.get_editor_property(attr)
            if v:
                abp_skel = v.get_path_name()
                p("[abp] %s=%s" % (attr, abp_skel))
                break
        except Exception:
            continue
    if abp_skel is None:
        # 生成类 CDO 路线
        try:
            gen = unreal.load_object(None, "%s.%s_C" % (ABP, ABP.rsplit("/", 1)[-1]))
            cdo = unreal.get_default_object(gen) if gen else None
            if cdo:
                for attr in ("TargetSkeleton", "target_skeleton"):
                    try:
                        v = cdo.get_editor_property(attr)
                        if v:
                            abp_skel = v.get_path_name()
                            p("[abp-cdo] %s=%s" % (attr, abp_skel))
                            break
                    except Exception:
                        continue
        except Exception as e:
            p("[abp] cdo probe fail: %r" % e)
else:
    p("[abp] load fail")

match_abp = (abp_skel is not None and mesh_skel is not None and abp_skel == mesh_skel)
p("[verdict-1] ABP目标骨架==网格骨架: %s" % match_abp)
if not match_abp:
    p("  => ABP 编译于其它骨架, 挂到本网格无法正确驱动 (UE 会拒绝赋值或运行时无效)")

# 3. 对照: VRM4U 版网格骨架 (ABP 的原生目标)
vrm_mesh = unreal.load_asset(VRM_MESH)
p("[vrm-mesh] skeleton=%s (ABP匹配=%s)" % (
    skel_path(vrm_mesh) if vrm_mesh else None,
    abp_skel is not None and vrm_mesh is not None and skel_path(vrm_mesh) == abp_skel))

# 4. 舞蹈动画的骨架 vs 网格骨架 (同名骨时可被 Sequencer 直接驱动, 不依赖 ABP)
dance = unreal.load_asset(DANCE)
if dance:
    d_skel = skel_path(dance)
    p("[dance] skeleton=%s" % d_skel)
    p("[verdict-2] 舞蹈骨架==网格骨架: %s" % (d_skel == mesh_skel))
    # 骨名包含性: 用 mesh 的 anim duck-test 不可行, 改用骨架长度对比
    try:
        mt = mesh.get_editor_property("skeleton")
        dt = dance.get_editor_property("skeleton")
        m_len = len(mt.get_editor_property("bone_tree")) if mt else -1
        d_len = len(dt.get_editor_property("bone_tree")) if dt else -1
        p("[bones] mesh_skel bones=%s, dance_skel bones=%s" % (m_len, d_len))
    except Exception as e:
        p("[bones] count fail: %r" % e)

p("[check] DONE")
flush()
