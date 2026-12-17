"""Rig 验证场景（Rig Review / Animation Validation）— BlenderMV 管线 QA 关卡。

定位（只验证不生产）：
  ① Blender 角色生产（per-character .blend，只读打开，绝不保存）
  ② 本脚本：Rig 验证
     - 自动化五类检查：骨架结构 / Rest Pose / 蒙皮权重 / 动画兼容 / 导出预检
     - 装配 Rig_Validation_Scene.blend（ue5rig 参照 + 各角色并排，library-link）
     - 落 mv-report/v1 envelope 报告（沿 _rigcheck/Tully_rigcheck.json 先例）
  ③ UE 交付（只导出 ② 判 PASS 的角色）

用法：
  blender -b -noaudio --python Scripts/MV/workflow/s03_rig/rig_validation.py -- \
      [--chars Tully,SourMiku] [--no-scene]

判定要点（经验教训固化）：
  - WuWa_MV_dance 教训：动作 fcurve 在动 ≠ 网格在动——约束覆盖或蒙皮断链
    都会让「动画正常」的假象。必须同时验证 action_reaches_bones 与
    action_reaches_mesh，二者缺一即 FAIL。
  - 跨角色尺度不可混拼（Miku ~20 单位 vs LanRuo ~133）：并排摆放按各自原点
    网格化排布，高度只做自检记录，不做横向硬比。
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import time

import bpy

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # Scripts/MV
ROOT = os.path.dirname(os.path.dirname(_MV))                                      # <工程根>
# mv_report.py 是 envelope 唯一事实源（纯 stdlib，可在 Blender 内导入）
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV"))
sys.path.insert(0, os.path.join(ROOT, "MV", "workflow"))
import mv_report  # noqa: E402
from config.naming import resolve_role_blend  # noqa: E402
ROLE = os.path.join(ROOT, "MV", "pro", "lib", "char")
RIGCHECK = os.path.join(ROOT, "MV", "workflow", "02_Rig", "_rigcheck")
# 标准 rig 仅存于 bak/template_legacy（lib/char 下没有 ue5rig.blend）
STANDARD_BLEND = os.path.join(ROOT, "MV", "pro", "bak", "template_legacy", "ue5rig.blend")
OUT_SCENE = os.path.join(RIGCHECK, "Rig_Validation_Scene.blend")
OUT_REPORT = os.path.join(RIGCHECK, "Rig_Validation_Report.json")

FPS_REQUIRED = 30.0


def log(msg):
    print("[RIGVAL] %s" % msg, flush=True)


def sha256_file(fp):
    h = hashlib.sha256()
    with open(fp, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_report(payload, *, verdict, counts, full_coverage=True):
    """mv-report/v1 完整 13 字段 envelope，经 mv_report 唯一事实源落盘。"""
    sources = [STANDARD_BLEND] + [char_path(c)
                                   for c in payload.get("characters", {})]
    data = mv_report.write_report(
        OUT_REPORT, payload, generator="RIG_VALIDATION",
        verdict=verdict, counts=counts,
        run_complete=True, full_coverage=full_coverage, sources=sources)
    return OUT_REPORT


# ---------------------------------------------------------------- 骨骼名识别
UE_BONE = re.compile(
    r"^(thigh|calf|foot|ball|upperarm|lowerarm|forearm|hand|thumb|index|"
    r"middle|ring|pinky|clavicle|shoulder|spine|neck|head|pelvis)", re.I)
MMD_BONE = re.compile(
    r"(センター|上半身|下半身|首|頭|肩|腕|肘|手首|足|ひざ|足首|つま先|親指|"
    r"人指|中指|薬指|小指)")
RIG_MECH = re.compile(r"^(MCH|DEF|ORG|mch|def|org)[-\._]")
TEST_BONE_PRIORITY = [
    r"upper_arm", r"upperarm", r"lower_arm", r"lowerarm", r"forearm",
    r"腕(\.|$)|^腕", r"thigh", r"shin", r"calf", r"ひざ", r"spine",
    r"^head$|\.head|head$", r"頭", r"hand", r"手首", r"clavicle", r"肩",
]


def bone_name_style(arm):
    names = [b.name for b in arm.data.bones]
    ue = sum(1 for n in names if UE_BONE.match(n))
    mmd = sum(1 for n in names if MMD_BONE.search(n))
    if ue > len(names) * 0.3:
        return "ue_naming"
    if mmd > len(names) * 0.3:
        return "mmd_original"
    return "other"


def pick_test_bones(arm, limit=8):
    """按优先级正则挑测试骨（四肢/脊柱优先，跳过机制骨）。

    Rigify 命名实测（SourMiku）：DEF-Spine1 / FK-Head / DEF-Eye.L —— 大写
    驼峰 + DEF-/FK-/ORG-/MCH- 前缀。正则须大小写不敏感，且优先 DEF-/FK-，
    避免 MCH-*/ORG-* 机制骨被驱动后不带动网格。
    """
    names = [b.name for b in arm.pose.bones]
    deform = [n for n in names
              if n.startswith(("DEF-", "def-", "FK-", "fk-"))]
    pool = deform + [n for n in names if not RIG_MECH.match(n)] + names
    picked = []
    for pat in TEST_BONE_PRIORITY:
        rx = re.compile(pat, re.I)
        for n in pool:
            if n not in picked and rx.search(n):
                picked.append(n)
                if len(picked) >= limit:
                    return picked
    return picked


# ---------------------------------------------------------------- 五类检查
def check_structure(arm):
    c, d = {}, {}
    d["bone_count"] = len(arm.data.bones)
    d["naming_style"] = bone_name_style(arm)
    roots = [b.name for b in arm.data.bones if b.parent is None]
    d["root_bones"] = roots
    c["armature_present"] = "PASS"
    # Rigify/ARP 等绑定架有 MCH-*/DEF-* 无父机制骨，属合法结构，豁免
    real_roots = [r for r in roots if not RIG_MECH.match(r)]
    c["unique_root"] = "PASS" if len(real_roots) <= 3 else "FAIL"
    scale = max(abs(v) for v in arm.scale)
    d["armature_scale"] = round(scale, 4)
    c["armature_scale_unit"] = "PASS" if abs(scale - 1.0) < 0.01 else "FAIL"
    phys = sum(1 for b in arm.data.bones
               if re.search(r"(physics|物理|裏|スカート物理)", b.name, re.I))
    d["physics_like_bones"] = phys
    c["structure"] = "PASS" if c["unique_root"] == "PASS" and \
        c["armature_scale_unit"] == "PASS" else "FAIL"
    return c, d


def check_rest_pose(arm, meshes, height):
    c, d = {}, {}
    d["mesh_world_height"] = round(height, 3)
    c["height_plausible"] = "PASS" if 0.3 < height < 400 else "FAIL"
    # 镜像对称：找 .L/.R 或 左/右 配对骨，比较 |x|
    names = [b.name for b in arm.data.bones]
    pairs = 0
    bad = []
    for n in names:
        if n.endswith(".L"):
            m = n[:-2] + ".R"
        elif "左" in n:
            m = n.replace("左", "右", 1)
        else:
            continue
        if m in names:
            pairs += 1
            dx = abs(arm.data.bones[n].head_local.x) - \
                abs(arm.data.bones[m].head_local.x)
            if abs(dx) > height * 0.1:
                bad.append("%s/%s dx=%.3f" % (n, m, dx))
    d["symmetry_pairs"] = pairs
    d["symmetry_bad"] = bad[:5]
    c["mirror_symmetry"] = "PASS" if (pairs == 0 or not bad) else "FAIL"
    c["rest_pose"] = "PASS" if c["height_plausible"] == "PASS" and \
        c["mirror_symmetry"] == "PASS" else "FAIL"
    return c, d


def check_skinning(arm, arms, meshes):
    c, d = {}, {}
    bound, unbound = [], []
    for m in meshes:
        mods = [md for md in m.modifiers if md.type == "ARMATURE"]
        if mods and any(md.object == arm for md in mods):
            bound.append(m.name)
        else:
            unbound.append(m.name)
    d["bound_meshes"] = bound
    d["unbound_meshes"] = unbound[:15]
    d["n_unbound"] = len(unbound)
    if not meshes:
        c["meshes_present"] = "FAIL"
        c["skinning"] = "FAIL"
        d["bound_ratio"] = 0.0
        return c, d
    ratio = len(bound) / len(meshes)
    d["bound_ratio"] = round(ratio, 3)
    c["meshes_present"] = "PASS"
    c["skinning"] = "PASS" if bound else "FAIL"
    # 零权重抽样（主绑定网格）
    if bound:
        m = bpy.data.objects[bound[0]]
        vgn = m.vertex_groups
        d["vertex_groups"] = len(vgn)
        bone_names = set()
        for a in arms:
            bone_names.update(b.name for b in a.data.bones)
        if vgn:
            vg_names = set(g.name for g in vgn)
            hit = len(vg_names & bone_names) / len(vg_names)
            d["vgroup_hit_ratio"] = round(hit, 3)
            # 顶点组允许含非骨组（形态键驱动/修改器用），分级而非一刀切
            c["vgroup_matches_bones"] = ("PASS" if hit > 0.9 else
                                         "WARN" if hit > 0.5 else "FAIL")
        else:
            c["vgroup_matches_bones"] = "FAIL"
    return c, d


def check_animation(arm, meshes, height, bound_names=None):
    """程序化测试动作： swing 关键骨 → 验证动作到达骨、到达网格、无爆炸。

    关键：fcurve 在动不算数（WuWa_MV_dance 教训），必须三层同验：
      action_reaches_bones  测试骨 pose 实际变化（约束覆盖即 FAIL）
      action_reaches_mesh   网格顶点实际位移（蒙皮断链即 FAIL）
      deformation_stable    包围盒无爆炸 / 无 NaN
    位移/包围盒只在**已绑定骨架的网格**上采样——未绑定网格（碰撞体/道具）
    永远不动，混入采样会稀释掉真实形变（首轮 SourMiku 实证）。
    """
    c, d = {}, {}
    sel = ([bpy.data.objects[n] for n in (bound_names or [])
            if n in bpy.data.objects][:6] or meshes[:6])
    test = pick_test_bones(arm)
    d["test_bones"] = test
    if not test or not meshes:
        c["animation"] = "FAIL"
        d["reason"] = "无可测试骨或无网格"
        return c, d
    sc = bpy.context.scene
    ad = arm.animation_data
    old_action = ad.action if ad else None
    for b in arm.pose.bones:
        b.rotation_mode = "XYZ"
    act = bpy.data.actions.new("RIGVAL_TEST_Swing")
    if ad is None:
        ad = arm.animation_data_create()
    ad.action = act
    # 坑（首轮实证）：sin(i·π/2) 五帧序列在帧 11（i=2）恰好是零交叉点，
    # 采样帧落在摆幅零点会误判「骨骼没动」。改三帧让帧 11（i=1）= +0.6 正峰。
    frames = [1, 11, 21]
    for i, f in enumerate(frames):
        sc.frame_set(f)
        ang = math.sin(i * math.pi / 2) * 0.6
        for n in test:
            # Y 轴是骨骼长轴（扭转），绕 Y 转头部/网格几乎不动——测量会
            # 误判「没动」。用 X+Z 混合轴保证可见摆动。
            arm.pose.bones[n].rotation_euler = (ang, 0.0, ang * 0.7)
            arm.pose.bones[n].keyframe_insert("rotation_euler", frame=f)
    # 坑（首轮实证）：骨架形变后的顶点位置在**评估网格**里
    # （evaluated_get(depsgraph).data），m.data.vertices 永远是未变形原网格——
    # 直接读 m.data 加 matrix_world 得到的位移恒为 0，会误判「网格没动」。
    def mesh_pts(m, n):
        dg = bpy.context.evaluated_depsgraph_get()
        mo = m.evaluated_get(dg)
        mw = mo.matrix_world
        return [mw @ v.co for v in mo.data.vertices[:n]]
    # 采样：帧 11（最大摆幅）的骨姿态与网格包围盒
    def sample_bbox():
        sc.frame_set(11)
        bpy.context.view_layer.update()
        pbq = {n: (arm.matrix_world @ arm.pose.bones[n].matrix).to_quaternion()
               for n in test}
        bb = None
        for m in sel:
            pts = mesh_pts(m, 4000)
            xs = [p.x for p in pts]; ys = [p.y for p in pts]; zs = [p.z for p in pts]
            lo = [min(xs), min(ys), min(zs)]; hi = [max(xs), max(ys), max(zs)]
            if bb is None:
                bb = [lo, hi]
            else:
                bb[0] = [min(a, b2) for a, b2 in zip(bb[0], lo)]
                bb[1] = [max(a, b2) for a, b2 in zip(bb[1], hi)]
        return pbq, bb
    def pose_quats():
        return {n: (arm.matrix_world @ arm.pose.bones[n].matrix).to_quaternion()
                for n in test}
    sc.frame_set(1)
    bpy.context.view_layer.update()
    rest_q = pose_quats()
    rest_bb = None
    for m in sel:
        pts = mesh_pts(m, 4000)
        xs = [p.x for p in pts]; ys = [p.y for p in pts]; zs = [p.z for p in pts]
        lo = [min(xs), min(ys), min(zs)]; hi = [max(xs), max(ys), max(zs)]
        if rest_bb is None:
            rest_bb = [lo, hi]
        else:
            rest_bb[0] = [min(a, b2) for a, b2 in zip(rest_bb[0], lo)]
            rest_bb[1] = [max(a, b2) for a, b2 in zip(rest_bb[1], hi)]
    pbm11_q, bb11 = sample_bbox()
    moved_bones = [n for n in test
                   if rest_q[n].rotation_difference(pbm11_q[n]).angle > 0.05]
    d["bones_moved"] = moved_bones
    c["action_reaches_bones"] = "PASS" if moved_bones else "FAIL"
    # 顶点位移：直接比较帧 1 vs 11 的世界坐标（评估网格）
    sc.frame_set(1); bpy.context.view_layer.update()
    base = [(m, mesh_pts(m, 2000)) for m in sel]
    sc.frame_set(11); bpy.context.view_layer.update()
    max_disp = 0.0
    nan = False
    for m, pts0 in base:
        for i, p in enumerate(mesh_pts(m, 2000)):
            d0 = pts0[i]
            if any(math.isnan(c2) for c2 in p):
                nan = True
                break
            max_disp = max(max_disp, (p - d0).length)
    d["max_vertex_displacement"] = round(max_disp, 5)
    d["nan_detected"] = nan
    c["action_reaches_mesh"] = "PASS" if (max_disp > height * 0.005 and not nan) \
        else "FAIL"
    # 稳定性：摆幅帧包围盒相对基准的缩放不爆炸
    dim1 = [b2 - a for a, b2 in zip(rest_bb[0], rest_bb[1])]
    dim2 = [b2 - a for a, b2 in zip(bb11[0], bb11[1])]
    ratios = [(b2 / a) if a > height * 0.01 else 1.0
              for a, b2 in zip(dim1, dim2)]
    d["bbox_dim_ratios"] = [round(r, 3) for r in ratios]
    c["deformation_stable"] = "PASS" if not nan and \
        all(0.3 < r < 3.0 for r in ratios) else "FAIL"
    c["animation"] = "PASS" if all(
        c[k] == "PASS" for k in ("action_reaches_bones", "action_reaches_mesh",
                                 "deformation_stable")) else "FAIL"
    # 还原现场（不保存，不留测试动作）
    ad.action = old_action
    if old_action is None and act.users == 0:
        bpy.data.actions.remove(act)
    sc.frame_set(1)
    return c, d


def check_export_precheck(scene, meshes, height):
    c, d = {}, {}
    d["fps"] = scene.render.fps
    d["unit_scale_length"] = round(scene.unit_settings.scale_length or 1.0, 5)
    c["fps_30"] = "PASS" if abs(scene.render.fps - FPS_REQUIRED) < 0.01 else "FAIL"
    non_identity = []
    for m in meshes:
        s = m.scale
        if max(abs(v - 1.0) for v in s) > 0.02:
            non_identity.append("%s scale=%s" % (m.name, [round(v, 3) for v in s]))
    d["non_identity_scale_meshes"] = non_identity[:8]
    c["mesh_transform_clean"] = "PASS" if not non_identity else "WARN"
    c["export_precheck"] = "PASS" if c["fps_30"] == "PASS" else "FAIL"
    return c, d


def char_path(name):
    """支持旧相对路径（Nikki/Nikki_MV）与新角色目录（SourMiku/SourMiku.blend）。"""
    return resolve_role_blend(ROLE, name)


# MV 场景里混入的源骨架（初音 MMD 控制骨），不是待验角色本体；
# 骨数远大于角色骨架，若按 max(len(bones)) 选会静默验错对象（历史 6/8 假 FAIL）。
SOURCE_ARMATURES = {"SourMiku_Rigging", "SourMiku_Rigging.001"}
# 部件骨架（头发/服装/饰品）顶点多但骨数少，不是角色本体；与
# workflow/s02_model/collect_model_registry.py 的 PART_ARM 同口径，避免两套结论冲突。
PART_ARM_TOKENS = ("hair", "skirt", "shirt", "vest", "boot", "glove",
                   "eyelash", "tear", "glasses", "necklace", "bra",
                   "attachment", "liquid")


def select_character_armature(arms, meshes):
    """选「角色本体骨架」，返回 (arm, evidence)。

    排除混入的源骨架与部件骨架后，按「骨数优先、蒙皮顶点数其次」排序。
    evidence 落进报告，保证「验的是哪根骨架」可复核，不再静默猜测。
    多骨架且候选骨数接近时标 low_confidence，由 check_character 判 FAIL。
    """
    votes = {}
    for m in meshes:
        nv = len(m.data.vertices)
        for md in m.modifiers:
            if md.type == "ARMATURE" and md.object is not None:
                votes[md.object.name] = votes.get(md.object.name, 0) + nv
    by_name = {a.name: a for a in arms}

    # 单骨架文件无选择歧义：本文件里唯一的骨架就是待验角色本体
    # （SourMiku.blend 实证——其骨架名恰为 SourMiku_Rigging，被排除规则
    # 误伤后兜底 low_confidence 误 FAIL）。多骨架场景仍走排除规则。
    if len(arms) == 1:
        a = arms[0]
        return a, {"rule": "single_armature", "skinned_verts": votes.get(a.name, 0),
                   "low_confidence": False, "candidates": [[a.name, votes.get(a.name, 0),
                                                            len(a.data.bones)]],
                   "excluded_source_rigs": [], "excluded_part_rigs": [],
                   "note": "文件内唯一骨架，无歧义"}

    def is_src(nm):
        return nm in SOURCE_ARMATURES or nm.startswith("SourMiku_Rigging")

    def is_part(nm):
        return any(t in nm.lower() for t in PART_ARM_TOKENS)

    clean = [a for a in arms if not is_src(a.name) and not is_part(a.name)]
    pool = clean or [a for a in arms if not is_src(a.name)]
    fallback_to_parts = not clean          # 所有非源骨架都被判成部件 → 选择不可靠
    if pool:
        ranked = sorted(pool,
                        key=lambda a: (len(a.data.bones), votes.get(a.name, 0)),
                        reverse=True)
        arm = ranked[0]
        low_conf = fallback_to_parts
        # 骨数接近 + 蒙皮投票也接近才算歧义；纯部件/物理骨架靠 votes 降权
        if len(ranked) >= 2 and \
                len(ranked[1].data.bones) >= len(arm.data.bones) * 0.5 and \
                abs(votes.get(ranked[1].name, 0) - votes.get(arm.name, 0)) \
                < max(1, votes.get(arm.name, 0) * 0.5):
            low_conf = True
        return arm, {
            "rule": "fallback_part_rigs_only" if fallback_to_parts
                    else "bone_count_then_skinning",
            "skinned_verts": votes.get(arm.name, 0),
            "low_confidence": low_conf,
            "candidates": [[a.name, votes.get(a.name, 0), len(a.data.bones)]
                           for a in ranked[:8]],
            "excluded_source_rigs": [a.name for a in arms if is_src(a.name)],
            "excluded_part_rigs": [a.name for a in arms
                                   if is_part(a.name) and not fallback_to_parts][:8],
            "note": "所有非源骨架均为部件骨架，选择不可靠" if fallback_to_parts else None,
        }
    return arms[0], {"rule": "fallback_only_source_rig", "skinned_verts": 0,
                     "low_confidence": True,
                     "note": "只剩源骨架，无法判定角色本体，需人工确认"}


# ---------------------------------------------------------------- 逐角色
def check_character(name):
    fp = char_path(name)
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and
              len(o.data.vertices) > 0]
    rep = {"file": fp, "armatures": len(arms), "meshes": len(meshes)}
    if not arms:
        rep["checks"] = {"armature_present": "FAIL"}
        rep["fails"] = ["armature_present"]
        rep["details"] = {"note": "无骨架：未绑定模型，需先回①生产场景绑定"}
        rep["verdict"] = "FAIL"
        return name, rep
    arm, sel_ev = select_character_armature(arms, meshes)
    rep["armature"] = arm.name
    rep["armature_selection"] = sel_ev
    rep["armatures_all"] = {a.name: len(a.data.bones) for a in arms}
    # 世界包围盒高度：用骨端点估计（网格世界高在蒙皮异常时不可信）
    heads = [arm.matrix_world @ b.head_local for b in arm.data.bones]
    tails = [arm.matrix_world @ b.tail_local for b in arm.data.bones]
    zs = [p.z for p in heads + tails]
    height = max(zs) - min(zs)
    c1, d1 = check_structure(arm)
    c2, d2 = check_rest_pose(arm, meshes, height)
    c3, d3 = check_skinning(arm, arms, meshes)
    c4, d4 = check_animation(arm, meshes, height,
                             bound_names=d3.get("bound_meshes"))
    c5, d5 = check_export_precheck(sc, meshes, height)
    checks = {}
    checks.update(c1); checks.update(c2); checks.update(c3)
    checks.update(c4); checks.update(c5)
    # 「验的是哪根骨架」必须可信：无蒙皮投票的兜底选择直接判 FAIL，不放行
    checks["armature_selection_confident"] = (
        "FAIL" if sel_ev.get("low_confidence") else "PASS")
    # 功能证据驱动的缩放分级（HG_Abby/Naraka/SwordMaiden 2026-11-14 实证）：
    # 作者有意把骨架缩放 1.6~1.8 且动画三层全 PASS——死契约「必须 1.0」判
    # FAIL 属过严；WuWa 教训的真危险是「缩放异常 + 功能坏」。故：非 1.0 但
    # action_reaches_bones/mesh + deformation_stable 全 PASS → 降 WARN；
    # 任一功能项 FAIL → 保持 FAIL 拦截。
    if checks.get("armature_scale_unit") == "FAIL" and all(
            checks.get(k) == "PASS" for k in
            ("action_reaches_bones", "action_reaches_mesh", "deformation_stable")):
        checks["armature_scale_unit"] = "WARN"
        d1["scale_note"] = ("非 1.0 骨架缩放（%.2f）但动画/形变三层功能验证全 "
                            "PASS（作者有意缩放），按功能证据降级 WARN"
                            % d1.get("armature_scale", 1.0))
    # structure 跟随重算：unique_root FAIL 维持 FAIL；仅因 scale_unit 触发的
    # FAIL 同步降 WARN（unique_root PASS 且 scale_unit 已降）
    if checks.get("structure") == "FAIL" and checks.get("unique_root") == "PASS" \
            and checks.get("armature_scale_unit") == "WARN":
        checks["structure"] = "WARN"
        d1["structure_note"] = "structure FAIL 仅由 scale_unit 引起，随功能证据同步降级 WARN"
    rep["checks"] = checks
    rep["details"] = {"structure": d1, "rest_pose": d2, "skinning": d3,
                      "animation": d4, "export": d5}
    fails = [k for k, v in checks.items() if v == "FAIL"]
    rep["fails"] = fails
    rep["verdict"] = "FAIL" if fails else "PASS"
    return name, rep


# ---------------------------------------------------------------- 场景装配
def build_scene(char_names):
    """装配只读验证场景：ue5rig 参照 + 各角色 library-link 并排，不改动源文件。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.unit_settings.scale_length = 0.01
    for coll_name in ("_Reference", "Characters_ToValidate"):
        c = bpy.data.collections.new(coll_name)
        sc.collection.children.link(c)
    ref = bpy.data.collections["_Reference"]
    val = bpy.data.collections["Characters_ToValidate"]

    def link_scene(filepath, coll, offset, label):
        """library-link 整个源文件，实例化其根集合（不改动链接成员关系）。

        坑：链接对象的 users_collection 是链接集合，对其 unlink 会报
        "Collection is linked"。只读装配的正确姿势是加载源集合并整体实例化。
        """
        before = set(bpy.data.collections)
        with bpy.data.libraries.load(filepath, link=True) as (src, dst):
            dst.collections = list(src.collections)
        loaded = [c for c in bpy.data.collections if c not in before]
        if not loaded:
            return None
        loaded_set = set(loaded)
        # 根集合 = 没有被其他已加载集合作为子级引用的
        child_ids = set()
        for c in loaded:
            for child in c.children:
                child_ids.add(child.name)
        roots = [c for c in loaded if c.name not in child_ids]
        grp = bpy.data.collections.new(label)
        coll.children.link(grp)
        for i, rc in enumerate(roots):
            inst = bpy.data.objects.new("%s_%02d" % (label, i), None)
            inst.instance_type = "COLLECTION"
            inst.instance_collection = rc
            inst.location = (offset[0] + i * 0.01, offset[1], offset[2])
            grp.objects.link(inst)
        return grp

    link_scene(STANDARD_BLEND, ref, (0.0, 0.0, 0.0), "REF_ue5rig")
    # 并排网格：间距按参考骨架高度的比例，避免穿插
    spacing = 3.0
    for i, name in enumerate(char_names):
        fp = char_path(name)
        x = ((i % 4) + 1) * spacing
        y = -(i // 4) * spacing
        link_scene(fp, val, (x, y, 0.0), "Char_%s" % name)
    # 地面网格（脚底对齐参照）
    bpy.ops.mesh.primitive_plane_add(size=40, location=(5, -1.5, 0))
    ground = bpy.context.object
    ground.name = "REF_Ground"
    for uc in list(ground.users_collection):
        uc.objects.unlink(ground)
    ref.objects.link(ground)
    os.makedirs(RIGCHECK, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_SCENE)
    return OUT_SCENE


# ---------------------------------------------------------------- 主流程
DEFAULT_CHARS = ["Tully", "SourMiku", "珊迪旗袍", "HumGen/HG_Abby_MV",
                 "Nikki/Nikki_MV", "Naraka/Naraka_MV_animfix2",
                 "SwordMaiden/SwordMaiden_MV",
                 "WuWa/WuWa_MV_meta_pilot_gasp_fix"]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--chars", default=",".join(DEFAULT_CHARS))
    ap.add_argument("--no-scene", action="store_true")
    a = ap.parse_args(argv)
    chars = [c.strip() for c in a.chars.split(",") if c.strip()]
    log("characters=%s scene=%s" % (chars, not a.no_scene))

    payload = {"characters": {}, "scene_blend": None}
    overall = {"PASS": 0, "WARN": 0, "FAIL": 0, "INFO": 0}
    for name in chars:
        try:
            _, rep = check_character(name)
        except Exception as e:
            import traceback
            rep = {"file": char_path(name),
                   "verdict": "FAIL",
                   "error": "%s: %s" % (type(e).__name__, e),
                   "traceback": traceback.format_exc()[-400:]}
            log("检查异常 %s: %s" % (name, e))
        payload["characters"][name] = rep
        for v in rep.get("checks", {}).values():
            if v in overall:
                overall[v] += 1
        log("%-12s %s fails=%s" % (name, rep.get("verdict"),
                                   rep.get("fails", rep.get("error", ""))))
        # 还原空场景再开下一个文件（open_mainfile 已换场景，无需额外清理）

    if not a.no_scene:
        try:
            out = build_scene(chars)
            payload["scene_blend"] = out
            payload["scene_blend_sha256"] = sha256_file(out)
            log("场景已保存: %s" % out)
        except Exception as e:
            import traceback
            payload["scene_error"] = "%s: %s" % (type(e).__name__, e)
            overall["FAIL"] += 1
            log("场景装配异常: %s" % e)
    payload["counts"] = overall
    verdict = "PASS" if overall["FAIL"] == 0 else "FAIL"
    payload["verdict"] = verdict
    full_coverage = sorted(chars) == sorted(DEFAULT_CHARS)
    out = write_report(payload, verdict=verdict, counts=overall,
                       full_coverage=full_coverage)
    log("REPORT=%s verdict=%s counts=%s" % (out, verdict, overall))
    return verdict


sys.exit(0 if main() == "PASS" else 1)


