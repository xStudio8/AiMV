# -*- coding: utf-8 -*-
"""把「最初的声音_5.2_night.blend」拆成模块资产库 + 轻量主文件。

大型项目标准做法: 主文件(map/)只放场景设置与 Library Link 引用, 角色/相机/
灯光/环境各自是独立 .blend 资产库。源 .blend 与源贴图全程不改动。

产物:
  Assets/mv/pro/lib/char/SourMiku/SourMiku.blend               骨架+网格+WGT+布料代理+材质+动作
  Assets/mv/pro/lib/cam/camera.blend     3 台相机 + 回链 role 骨架
  Assets/mv/pro/lib/lgt/light.blend       2 盏 Spot + 回链 role 骨架
  Assets/mv/pro/lib/env/env.blend           World(黑背景) + 空入口集合
  Assets/mv/pro/lib/maps/最初的声音_5.2_night_Master.blend   轻量主文件
  Saved/MV/Log/<日期>/s02_model/ChuyingSplit_<module>_result.txt
  Saved/MV/Log/<日期>/s02_model/ChuyingSplit_manifest.json

为什么要绝对路径化: 模块放进子目录后, 源工程的 //textures\\*.png、
//outfit_night\\*.png、//proxy\\*.abc 会相对到子目录而全部失效。

为什么要回链骨架: Camera-口型检查 / Camera-固定镜头 / 两盏 Spot 有
CHILD_OF / COPY_LOCATION 约束指向 SourMiku_Rigging, 删掉骨架会清空约束
target, 灯光就不再跟随角色。相机 DOF 的 focus_object 同样指向骨架
(subtarget=DEF-Eye.R), 不回链会让整张渲帧失焦。

为什么主文件的合成器节点组要做本地副本: 源工程 Compositing Nodetree
引用了 5569 帧的「最初的声音」Action(约 16MB), 所以不能在主文件留原版
本地节点组; 直接 link env 的节点组也不行 —— 它的 Render Layers 指向
env.blend 的空 Scene(无相机), 渲染会报「无法渲染, 没有摄像机」而取消。
做法: link 进来后 copy() 一份本地副本, 把 Render Layers.scene 重指到主
Scene; 组内 Action/贴图仍是 linked 引用, 主文件体积不受影响。

跑法 (顺序固定, 每个模块一个干净 Blender 进程):
  foreach ($m in 'role','camera','light','env','master') {
    $env:MV_MODULE = $m
    blender.exe -b "最初的声音_5.2_night.blend" --python split_chuying_modules.py
  }
环境变量:
  MV_MODULE     role | camera | light | env | master  (默认 role)
  MV_SPLIT_SRC  源 .blend 路径(可选)
"""
import json
import os
import time
import traceback

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
SRC_DIR = os.path.join(ROOT, "Assets", "mv", "pro")
SRC = os.environ.get("MV_SPLIT_SRC") or os.path.join(
    SRC_DIR, "最初的声音_5.2_night.blend")
MODULE = os.environ.get("MV_MODULE", "role").strip().lower()
import sys
_mv = os.path.join(ROOT, "Scripts", "MV")
if _mv not in sys.path:
    sys.path.insert(0, _mv)
import mv_log
LOG_DIR = mv_log.log_dir(stage="s02_model")
REPORT = os.path.join(LOG_DIR, "ChuyingSplit_%s_result.txt" % MODULE)
MANIFEST = os.path.join(LOG_DIR, "ChuyingSplit_manifest.json")

FILES = {
    "role": os.path.join(SRC_DIR, "lib", "char", "SourMiku", "SourMiku.blend"),
    "camera": os.path.join(SRC_DIR, "lib", "cam", "camera.blend"),
    "light": os.path.join(SRC_DIR, "lib", "lgt", "light.blend"),
    "env": os.path.join(SRC_DIR, "lib", "env", "env.blend"),
}
MASTER = os.path.join(SRC_DIR, "lib", "maps", "最初的声音_5.2_night_Master.blend")
TOP = {
    "role": "CHUYING_ROLE",
    "camera": "CHUYING_CAMERA",
    "light": "CHUYING_LIGHT",
    "env": "CHUYING_ENV",
}
ORDER = ("role", "camera", "light", "env")
CAMERA_NAME = "Camera-相机动画"
ARMATURE_NAME = "SourMiku_Rigging"

# 当前 Blender 安装自带的 GN 资产库 (工程里旧链接指向 D: 盘, 已失效)
_INST = os.path.dirname(bpy.app.binary_path)
NODE_DIR = os.path.join(_INST, "5.2", "datafiles", "assets", "nodes")
if not os.path.isdir(NODE_DIR):
    NODE_DIR = None

LINES = []


def log(msg):
    LINES.append(str(msg))
    print("[SPLIT] %s" % msg)


def scene():
    return bpy.context.scene


def path_groups():
    return [getattr(bpy.data, k, []) for k in
            ("images", "cache_files", "sounds", "movieclips", "libraries")]


def absolutize_paths():
    """所有 // 外部路径转绝对; 并把能匹配上的 GN 库重定向到当前安装。"""
    n_abs = 0
    for group in path_groups():
        for it in group:
            p = getattr(it, "filepath", "")
            if p and p.startswith("//"):
                it.filepath = bpy.path.abspath(p)
                n_abs += 1
    n_remap = 0
    for lib in bpy.data.libraries:
        cur = bpy.path.abspath(lib.filepath)
        base = os.path.basename(cur)
        if NODE_DIR:
            cand = os.path.join(NODE_DIR, base)
            if os.path.isfile(cand) and os.path.normcase(cand) != os.path.normcase(cur):
                lib.filepath = cand
                n_remap += 1
    log("paths: absolute=%d node_libs_remapped=%d (node_dir=%s)" %
        (n_abs, n_remap, NODE_DIR))
    missing = []
    for group in path_groups():
        for it in group:
            p = getattr(it, "filepath", "")
            if p and not os.path.isfile(bpy.path.abspath(p)):
                missing.append(it.name)
    log("paths still missing=%s" % missing)
    return missing


def subtree_objects(coll):
    names = set(o.name for o in coll.objects)
    for ch in coll.children:
        names |= subtree_objects(ch)
    return names


def find_collection(root, name):
    for ch in root.children:
        if ch.name == name:
            return ch
    return None


def keep_for(module):
    root = scene().collection
    if module == "role":
        rig = find_collection(root, "Rig_Generated")
        mesh = find_collection(root, "Mesh")
        if rig is None or mesh is None:
            raise RuntimeError("源工程缺 Rig_Generated / Mesh 集合")
        return subtree_objects(rig) | subtree_objects(mesh)
    if module == "camera":
        return set(o.name for o in bpy.data.objects if o.type == "CAMERA")
    if module == "light":
        return set(o.name for o in bpy.data.objects if o.type == "LIGHT")
    return set()


def snapshot_constraints():
    snap = []
    for o in bpy.data.objects:
        for c in o.constraints:
            t = getattr(c, "target", None)
            if t is not None:
                snap.append((o.name, c.name, t.name,
                             getattr(c, "subtarget", "") or ""))
    return snap


def link_role_armature():
    """camera/light 模块回链 SourMiku.blend 的骨架, 供约束 target 使用。"""
    if not os.path.isfile(FILES["role"]):
        raise RuntimeError("必须先生成 SourMiku.blend: %s" % FILES["role"])
    with bpy.data.libraries.load(FILES["role"], link=True) as (src, dst):
        if ARMATURE_NAME not in src.objects:
            raise RuntimeError("SourMiku.blend 里没有 %s" % ARMATURE_NAME)
        dst.objects = [ARMATURE_NAME]
    arm = dst.objects[0]
    deps = bpy.data.collections.new("CHUYING_DEPS")
    scene().collection.children.link(deps)
    deps.objects.link(arm)
    deps.hide_render = True
    log("linked armature=%s from SourMiku.blend (linked=%s)" %
        (arm.name, bool(arm.library)))
    return arm


def relink_constraints(snap, arm):
    n = 0
    for owner_name, cname, target_name, subtarget in snap:
        o = bpy.data.objects.get(owner_name)
        if o is None:
            continue
        c = o.constraints.get(cname)
        if c is None or getattr(c, "target", None) is not None:
            continue
        if target_name != ARMATURE_NAME or arm is None:
            continue
        c.target = arm
        if subtarget:
            try:
                c.subtarget = subtarget
            except Exception as e:
                log("WARN subtarget %s.%s=%s: %r" %
                    (owner_name, cname, subtarget, e))
        n += 1
        log("relink %s.%s -> linked armature (subtarget=%s)" %
            (owner_name, cname, subtarget))
    return n


def snapshot_camera_dof():
    """相机 DOF 的 focus_object 也指向骨架, 删对象时同样会被清空。"""
    snap = []
    for cam in bpy.data.cameras:
        dof = getattr(cam, "dof", None)
        if dof and dof.focus_object:
            snap.append((cam.name, dof.focus_object.name,
                         getattr(dof, "focus_subtarget", "") or ""))
    return snap


def relink_camera_dof(snap, arm):
    n = 0
    for cam_name, target_name, subtarget in snap:
        cam = bpy.data.cameras.get(cam_name)
        if cam is None:
            continue
        dof = getattr(cam, "dof", None)
        if dof is None or dof.focus_object is not None:
            continue
        if target_name != ARMATURE_NAME or arm is None:
            continue
        dof.focus_object = arm
        if subtarget:
            try:
                dof.focus_subtarget = subtarget
            except Exception as e:
                log("WARN DOF focus_subtarget %s=%s: %r" %
                    (cam_name, subtarget, e))
        n += 1
        log("relink DOF %s -> linked armature (subtarget=%s)" %
            (cam_name, subtarget))
    return n


def strip_unused_local_actions():
    """env/master 里无对象引用、只靠 fake_user 挂着的 Action 约占 16MB。"""
    used = set()

    def consider(ad):
        if ad is not None and getattr(ad, "action", None) is not None:
            used.add(ad.action.as_pointer())

    for o in bpy.data.objects:
        consider(getattr(o, "animation_data", None))
    for m in bpy.data.meshes:
        ks = getattr(m, "shape_keys", None)
        if ks is not None:
            consider(getattr(ks, "animation_data", None))
    for group in (bpy.data.cameras, bpy.data.lights, bpy.data.materials,
                  bpy.data.worlds, bpy.data.node_groups, bpy.data.armatures):
        for it in group:
            consider(getattr(it, "animation_data", None))
    removed = []
    for a in list(bpy.data.actions):
        if a.library is None and a.as_pointer() not in used:
            removed.append(a.name)
            bpy.data.actions.remove(a)
    log("stripped unused local actions=%s" % removed)


def drop_empty_collections(coll, root):
    for ch in list(coll.children):
        drop_empty_collections(ch, root)
    if coll.name != root.name and not len(coll.objects) and not len(coll.children):
        bpy.data.collections.remove(coll)


def wrap_top(name):
    root = scene().collection
    top = bpy.data.collections.new(name)
    root.children.link(top)
    for ch in list(root.children):
        if ch.name == name:
            continue
        root.children.unlink(ch)
        top.children.link(ch)
    log("top collection=%s children=%s" %
        (name, [c.name for c in top.children]))
    return top


def purge():
    try:
        r = bpy.ops.outliner.orphans_purge(do_recursive=True)
        log("purge=%s" % (r,))
    except Exception as e:
        log("purge operator failed %r, fallback manual" % e)
        for attr in ("meshes", "armatures", "materials", "images", "actions",
                     "curves", "node_groups", "cameras", "lights", "worlds",
                     "cache_files", "lattices", "texts"):
            for it in list(getattr(bpy.data, attr, [])):
                if it.users == 0 and not it.use_fake_user:
                    try:
                        getattr(bpy.data, attr).remove(it)
                    except Exception:
                        pass


def setup_master_ui():
    """主文件默认视口设成确定可见、且能看到换装贴图的状态。

    真实 GUI 实测: SOLID+MATERIAL 只有灰白 viewport color; MATERIAL
    (Material Preview) 下 linked 材质不渲染、角色消失; RENDERED 在
    headless 保存时会被降级成 SOLID, 根本写不进 .blend。只有
    SOLID+color_type=TEXTURE 能直接画贴图、轻量、可持久化, 是 linked
    主文件唯一既可见又有颜色的默认视口。准确成片仍以 F12 为准。
    """
    import math
    from mathutils import Euler

    rot = Euler((math.radians(70.0), 0.0, math.radians(20.0)),
                "XYZ").to_quaternion()
    # 先切 workspace 再设视口: 切换会重建 GL 相关 space 状态。
    try:
        win = bpy.context.window
        if win and "Layout" in bpy.data.workspaces:
            win.workspace = bpy.data.workspaces["Layout"]
    except Exception:
        pass
    n = 0
    for screen in bpy.data.screens:
        if screen.name != "Layout":
            continue
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            sp = area.spaces.active
            rv = sp.region_3d
            rv.view_perspective = "PERSP"
            rv.view_location = (0.0, 0.0, 1.0)
            rv.view_distance = 8.0
            rv.view_rotation = rot
            try:
                rv.view_camera_zoom = 0.0
                rv.view_camera_offset = (0.0, 0.0)
            except Exception:
                pass
            sp.shading.type = "SOLID"
            sp.shading.color_type = "TEXTURE"
            sp.overlay.show_overlays = True
            sp.overlay.show_floor = True
            sp.overlay.show_axis_x = True
            sp.overlay.show_axis_y = True
            sp.clip_start = 0.01
            sp.clip_end = 1000.0
            n += 1
    log("master UI: Layout v3d=%d -> PERSP/SOLID/TEXTURE/overlays, dist=8.0" % n)


def save(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        bpy.context.preferences.filepaths.save_version = 0
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    log("saved %s (%.2f MB)" % (path, os.path.getsize(path) / 1048576.0))


def dump_state(tag):
    log("%s objects=%d collections=%d images=%d actions=%d "
        "cache_files=%d libraries=%d meshes=%d" %
        (tag, len(bpy.data.objects), len(bpy.data.collections),
         len(bpy.data.images), len(bpy.data.actions),
         len(getattr(bpy.data, "cache_files", [])),
         len(bpy.data.libraries), len(bpy.data.meshes)))


def build_asset(module):
    absolutize_paths()
    keep = keep_for(module)
    snap = snapshot_constraints()
    dof_snap = snapshot_camera_dof()
    removed = 0
    for o in list(bpy.data.objects):
        if o.name not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
            removed += 1
    log("module=%s keep=%d removed=%d" % (module, len(keep), removed))

    if module in ("camera", "light"):
        arm = link_role_armature()
        n = relink_constraints(snap, arm)
        log("relinked_constraints=%d" % n)
        n_dof = relink_camera_dof(dof_snap, arm)
        log("relinked_dof=%d" % n_dof)

    drop_empty_collections(scene().collection, scene().collection)
    wrap_top(TOP[module])
    if module == "env":
        strip_unused_local_actions()
    purge()
    dump_state("after purge")
    save(FILES[module])


def build_master():
    for mod in ORDER:
        if not os.path.isfile(FILES[mod]):
            raise RuntimeError("缺少模块文件: %s" % FILES[mod])
    absolutize_paths()

    # 清空本地内容: 主文件只留场景设置和链接引用
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    root = scene().collection
    for ch in list(root.children):
        bpy.data.collections.remove(ch)
    scene().world = None
    strip_unused_local_actions()
    purge()
    dump_state("master cleaned")

    for mod in ORDER:
        with bpy.data.libraries.load(FILES[mod], link=True) as (src, dst):
            names = [n for n in src.collections if n == TOP[mod]]
            if not names:
                raise RuntimeError("%s 里没有集合 %s (有: %s)" %
                                   (FILES[mod], TOP[mod], list(src.collections)))
            dst.collections = names
        for c in dst.collections:
            root.children.link(c)
        log("linked %-6s collection=%s" % (mod, TOP[mod]))

    with bpy.data.libraries.load(FILES["env"], link=True) as (src, dst):
        dst.worlds = ["World"] if "World" in src.worlds else []
    if dst.worlds:
        scene().world = dst.worlds[0]
        log("linked world=%s (linked=%s)" %
            (dst.worlds[0].name, bool(dst.worlds[0].library)))

    # 合成器: 以 env 的 linked 节点组为模板做本地副本, 不直接挂 linked 组。
    # linked 组的 Render Layers 节点指向 env.blend 的空 Scene(0 对象/无相机),
    # 渲染时会报「无法渲染, 没有摄像机」并整个 CANCELLED。副本只重指该 scene,
    # 组内 Action/贴图仍是 linked 引用, 主文件不会重新写入那份 16MB 本地 Action。
    try:
        with bpy.data.libraries.load(FILES["env"], link=True) as (src, dst):
            dst.node_groups = (["Compositing Nodetree"]
                               if "Compositing Nodetree" in src.node_groups
                               else [])
        if dst.node_groups:
            linked_ng = dst.node_groups[0]
            for ng in list(bpy.data.node_groups):
                if ng.library is None and ng.name.startswith(
                        "Compositing Nodetree"):
                    ad = getattr(ng, "animation_data", None)
                    if ad is not None:
                        ad.action = None
            local_ng = linked_ng.copy()
            local_ng.name = "Compositing Nodetree (Master)"
            rl = [n for n in local_ng.nodes if n.type == "R_LAYERS"]
            for n in rl:
                n.scene = scene()
            scene().compositing_node_group = local_ng
            log("compositor=%s (local copy, relink %d Render Layers -> %s)" %
                (local_ng.name, len(rl), scene().name))
        else:
            log("WARN env.blend 里没有 Compositing Nodetree")
    except Exception as e:
        log("WARN linked compositor failed: %r" % e)

    cam = bpy.data.objects.get(CAMERA_NAME)
    if cam is None:
        log("WARN 未找到相机 %s, 现有=%s" %
            (CAMERA_NAME, [o.name for o in bpy.data.objects
                           if o.type == "CAMERA"]))
    else:
        try:
            scene().camera = cam
            log("scene.camera=%s (linked=%s)" % (cam.name, bool(cam.library)))
        except Exception as e:
            log("ERROR 无法把 linked 相机设为 scene.camera: %r" % e)

    sc = scene()
    log("scene %d..%d @%dfps %dx%d engine=%s camera=%s world=%s" %
        (sc.frame_start, sc.frame_end, sc.render.fps,
         sc.render.resolution_x, sc.render.resolution_y,
         sc.render.engine, sc.camera.name if sc.camera else None,
         sc.world.name if sc.world else None))
    strip_unused_local_actions()
    purge()
    dump_state("master linked")
    setup_master_ui()
    save(MASTER)

    missing = []
    for group in path_groups():
        for it in group:
            p = getattr(it, "filepath", "")
            if p and not os.path.isfile(bpy.path.abspath(p)):
                missing.append(it.name)
    manifest = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_blend": SRC,
        "master": MASTER,
        "master_size_mb": round(os.path.getsize(MASTER) / 1048576.0, 3),
        "source_size_mb": round(os.path.getsize(SRC) / 1048576.0, 3),
        "blender": bpy.app.binary_path,
        "node_asset_dir": NODE_DIR,
        "modules": {
            mod: {
                "file": FILES[mod],
                "collection": TOP[mod],
                "size_mb": round(os.path.getsize(FILES[mod]) / 1048576.0, 3),
            } for mod in ORDER
        },
        "master_missing_paths": missing,
    }
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    log("manifest -> %s" % MANIFEST)


def main():
    if MODULE not in ORDER + ("master",):
        raise RuntimeError("未知 MV_MODULE=%s" % MODULE)
    os.makedirs(LOG_DIR, exist_ok=True)
    log("=" * 68)
    log("module=%s src=%s" % (MODULE, bpy.data.filepath))
    log("blender=%s" % bpy.app.binary_path)
    if MODULE == "master":
        build_master()
    else:
        build_asset(MODULE)
    log("DONE module=%s" % MODULE)


try:
    main()
except Exception as e:
    log("ERROR: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print("[SPLIT] report -> %s" % REPORT)
