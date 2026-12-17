# -*- coding: utf-8 -*-
"""MPFB 2 + MakeClothes：并列备选的角色建模/制衣试作链路（PoC）。

定位：与 Divine Cut + MustardUI wardrobe **并列**，不替代当前换装方案；
产物只在 workflow/s02_model/mpfb/trial/，不写 wardrobe/、不进 SourMiku.blend / Master.blend，
也**尚未接入 FBX / UE**（.mhclo 是 MakeHuman 文本描述，需 load_clothes 回读，
.obj 只有静态几何、无骨架/材质/顶点组）。

三种运行方式（--doctor/--probe 只读，--build 才写产物）：
  python mpfb_makeclothes_workflow.py --doctor
  blender -b --python mpfb_makeclothes_workflow.py -- --probe
  blender -b --python mpfb_makeclothes_workflow.py -- --doctor --build [--outfit NAME]

路线依据（2026-11-07 本机核实）：
  MPFB 2.0.18 已启用，blender_manifest.toml 声明 blender_version_min=4.2.0；
  本链路针对 MPFB 生成的 hm08 基模，用 **MPFB 内置 MakeClothes**。
  独立 MakeClothes 2.3.1 按本项目路线不启用：它位于嵌套一层的外层目录、
  Blender 无法识别，且其 README 自述面向 MakeHuman v2 / 非 hm08 网格。
  （在线资产创建文档曾把独立插件称作 deprecated，但该依据未随本机插件包
  分发，故这里不把「弃用」当官方定论。）

产物：Scripts/MV/workflow/s02_model/mpfb/trial/  （.blend / .mhclo / .obj）
报告：Saved/MV/Log/<YYYYMMDD>/MPFB_<mode>_<HHMMSS>_<ms>.json
"""
import argparse
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import time
import traceback
import uuid

try:
    import bpy
except ImportError:
    bpy = None

MPFB_KEY = "bl_ext.blender_org.mpfb"
CORE_OPS = (
    "create_human",
    "extract_makeclothes_clothes",
    "mark_makeclothes_clothes",
    "check_makeclothes_clothes",
    "write_makeclothes_clothes",
    "write_makeclothes_library",
    "basemesh_xref",
    "load_clothes",
    "load_library_clothes",
)
# 唯一事实源：blender_workflow.py 的 check_mpfb 会动态加载本常量，
# 再与插件目录里的真实 .py 文件做双向比对，避免两边清单各自漂移。
MPFB_OP_MODULES = (
    "__init__.py", "bmxref.py", "checkclothes.py", "clothescommon.py",
    "extractclothes.py", "gendelete.py", "genuuid.py", "legacyimport.py",
    "markclothes.py", "writeclothes.py", "writeclotheslibrary.py",
)
ARTIFACTS = []


def log(msg):
    print("[MPFB] %s" % msg, flush=True)


def project_root():
    """按任意 *.uproject 上溯，与同目录其它工具口径一致。"""
    starts = []
    if os.environ.get("MV_PROJECT_ROOT"):
        starts.append(os.environ["MV_PROJECT_ROOT"])
    if bpy is not None and bpy.data.filepath:
        starts.append(os.path.dirname(os.path.abspath(bpy.data.filepath)))
    starts.append(os.path.dirname(os.path.abspath(__file__)))
    for start in starts:
        cur = os.path.abspath(start)
        for _ in range(8):
            try:
                if any(x.endswith(".uproject") for x in os.listdir(cur)):
                    return cur
            except OSError:
                pass
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    raise RuntimeError("找不到工程根（*.uproject）；可设 MV_PROJECT_ROOT")


def _version_key(name):
    parts = re.findall(r"\d+", name)
    return tuple(int(x) for x in parts) if parts else (0,)


def blender_user_root():
    """定位 Blender 用户配置目录：优先当前 bpy 版本，其次按数字取最高版本。"""
    base = os.environ.get("APPDATA")
    if not base:
        base = (os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
                if os.name == "nt"
                else os.path.join(os.path.expanduser("~"), ".config"))
    root = os.path.join(base, "Blender Foundation", "Blender")
    if not os.path.isdir(root):
        return None
    if bpy is not None:
        preferred = "%d.%d" % tuple(bpy.app.version[:2])
        if os.path.isdir(os.path.join(root, preferred)):
            return os.path.join(root, preferred)
    versions = sorted((v for v in os.listdir(root)
                       if os.path.isdir(os.path.join(root, v))),
                      key=_version_key, reverse=True)
    return os.path.join(root, versions[0]) if versions else None


def report_path(root, mode):
    d = os.path.join(root, "Scripts", "MV", "..", "..", "Saved", "MV", "Log",
                     time.strftime("%Y%m%d"), "s02_model")
    stamp = "%s_%03d" % (time.strftime("%H%M%S"),
                         int(round(time.time() * 1000)) % 1000)
    return os.path.join(d, "MPFB_%s_%s.json" % (mode, stamp))


def stamp_now():
    return "%s_%03d" % (time.strftime("%H%M%S"),
                        int(round(time.time() * 1000)) % 1000)


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, name, detail=""):
        self.items.append({"level": level, "name": name, "detail": detail})
        log("%-4s %-36s %s" % (level, name, detail))

    @property
    def counts(self):
        out = {"PASS": 0, "WARN": 0, "FAIL": 0, "INFO": 0}
        for item in self.items:
            out[item["level"]] = out.get(item["level"], 0) + 1
        return out

    @property
    def verdict(self):
        c = self.counts
        if c["FAIL"]:
            return "FAIL"
        return "PASS_WITH_WARN" if c["WARN"] else "PASS"


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def mpfb_op_dir(bur):
    return os.path.join(bur, "extensions", "blender_org", "mpfb",
                        "ui", "create_assets", "makeclothes", "operators")


def static_doctor(root, rep):
    """纯标准库体检：不依赖 bpy，可在系统 python 下跑。"""
    bur = blender_user_root()
    if not bur:
        rep.add("FAIL", "blender_user_dir", "找不到 Blender 用户配置目录")
        return
    rep.add("PASS", "blender_user_dir", bur)
    ext = os.path.join(bur, "extensions", "blender_org", "mpfb")
    manifest = os.path.join(ext, "blender_manifest.toml")
    try:
        txt = read_text(manifest)
        version = next((l.split("=")[1].strip().strip('"')
                        for l in txt.splitlines()
                        if l.strip().startswith("version ")), "?")
        minver = next((l.split("=")[1].strip().strip('"')
                       for l in txt.splitlines()
                       if l.strip().startswith("blender_version_min")), "?")
        rep.add("PASS", "mpfb_manifest",
                "version=%s blender_version_min=%s" % (version, minver))
    except OSError as e:
        rep.add("FAIL", "mpfb_manifest", "%s 不可读: %r" % (manifest, e))
        return
    opdir = mpfb_op_dir(bur)
    actual = (sorted(f for f in os.listdir(opdir) if f.endswith(".py"))
              if os.path.isdir(opdir) else [])
    missing = sorted(set(MPFB_OP_MODULES) - set(actual))
    extra = sorted(set(actual) - set(MPFB_OP_MODULES))
    if missing:
        rep.add("FAIL", "mpfb_makeclothes_ops",
                "缺 %d 个模块: %s" % (len(missing), missing))
    else:
        rep.add("PASS", "mpfb_makeclothes_ops",
                "%d 个 operator 模块齐备（实际 %d 个 .py）" %
                (len(MPFB_OP_MODULES), len(actual)))
    if extra:
        rep.add("INFO", "mpfb_ops_new_modules",
                "插件新增模块（不阻塞）: %s" % extra)
    data = os.path.join(ext, "data")
    gz = 0
    if os.path.isdir(data):
        for _, _, files in os.walk(data):
            gz += sum(1 for f in files if f.endswith(".gz"))
    rep.add("PASS" if gz else "WARN", "mpfb_asset_data",
            "%d 个打包资产" % gz)
    legacy = os.path.join(bur, "scripts", "addons",
                          "community-plugins-makeclothes-master")
    legacy_init = os.path.join(legacy, "makeclothes", "__init__.py")
    if os.path.isfile(legacy_init):
        nested = not os.path.isfile(os.path.join(legacy, "__init__.py"))
        rep.add("INFO", "legacy_makeclothes",
                "独立 MakeClothes 2.3.1 位于嵌套目录%s；按项目路线不启用"
                "（本链路用 MPFB 内置工具处理 hm08 基模）" %
                ("、Blender 无法识别" if nested else ""))
    else:
        rep.add("INFO", "legacy_makeclothes", "未安装独立 MakeClothes")
    rep.add("INFO", "trial_dir",
            os.path.join(root, "Scripts", "MV", "_debug", "mpfb_trial"))


def op_registered(name):
    try:
        getattr(bpy.ops.mpfb, name).get_rna_type()
        return True
    except Exception:
        return False


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)


def ensure_mc_properties(rep):
    """显式导入面板模块，拿到 MAKECLOTHES_PROPERTIES 配置集。

    坑有两层：① MC_available_groups 是 makeclothespanel.py 导入时才
    add_property 的动态 enum；② BlenderConfigSet 的全名前缀是
    "MPFB_" + "MC_"，即 scene.MPFB_MC_available_groups，直接写
    scene.MC_available_groups 必然 AttributeError。统一用插件自己的
    SceneConfigSet.set_value / get_value，而不是猜属性名。
    """
    panel = importlib.import_module(
        "bl_ext.blender_org.mpfb.ui.create_assets.makeclothes.makeclothespanel")
    cfg = panel.MAKECLOTHES_PROPERTIES
    keys = sorted(cfg.get_keys())
    rep.add("PASS" if "available_groups" in keys else "FAIL",
            "mc_config_keys", keys)
    return cfg


def select_pair(basemesh, clothes):
    """check / xref / write 都要求 basemesh 与 clothes 同时被选中。"""
    bpy.ops.object.select_all(action='DESELECT')
    basemesh.select_set(True)
    clothes.select_set(True)
    bpy.context.view_layer.objects.active = clothes


def ensure_uuid(cloth, rep):
    from bl_ext.blender_org.mpfb.entities.objectproperties import GeneralObjectProperties
    val = GeneralObjectProperties.get_value("uuid", entity_reference=cloth)
    if not val:
        val = str(uuid.uuid4())
        GeneralObjectProperties.set_value("uuid", val, entity_reference=cloth)
    rep.add("PASS", "clothes_uuid", str(val))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def artifact_record(path):
    try:
        size = os.path.getsize(path)
        digest = sha256_file(path)
        return {"file": os.path.basename(path), "bytes": size,
                "sha256": digest}
    except OSError as e:
        return {"file": os.path.basename(path), "error": repr(e)}


def probe_legacy_addon(rep):
    """在当前 Blender 进程里试注册独立 MakeClothes，不改动用户目录。

    注意它并非独立子进程：register() 会往 bpy.types.Scene 加 MH_* / mcTabs
    属性，unregister() 只注销类、不清理这些属性。名称与 MPFB 的
    MPFB_MC_*、MustardUI 的 MustardUI_Settings 不冲突，仅进程内存在。
    """
    bur = blender_user_root()
    root = os.path.join(bur, "scripts", "addons",
                        "community-plugins-makeclothes-master") if bur else None
    if not root or not os.path.isdir(root):
        rep.add("INFO", "legacy_register", "未安装，跳过")
        return
    sys.path.insert(0, root)
    try:
        import makeclothes
        makeclothes.register()
        rep.add("PASS", "legacy_register",
                "2.3.1 可在 %s 注册 %d 个类（仅兼容性探测）" %
                (bpy.app.version_string,
                 len(makeclothes.MAKECLOTHES2_CLASSES)))
        try:
            makeclothes.unregister()
        except Exception:
            pass
    except Exception as e:
        rep.add("INFO", "legacy_register",
                "独立插件在本版本不可用（按项目路线不启用）: %r" % e)


def reopen_check(blend, rep):
    """启动独立 Blender 进程重新打开磁盘上的 .blend，验证持久化结果。

    同进程不行：save_as_mainfile 会把当前文件路径设为刚保存的文件，
    bpy.data.libraries.load() 随后报 "Cannot load from the current blend file"。
    """
    expr = ("import bpy,json; print('MPFB_REOPEN=' + json.dumps("
            "[(o.name,o.type,len(o.data.vertices) if o.type=='MESH' else 0) "
            "for o in bpy.context.scene.objects]))")
    cmd = [bpy.app.binary_path, "-b", blend, "--python-expr", expr]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240)
        line = next((l for l in (r.stdout or "").splitlines()
                     if "MPFB_REOPEN=" in l), None)
        if not line:
            rep.add("FAIL", "blend_reopen_check",
                    "子进程未返回结果: %s" % (r.stdout or "")[-200:])
            return
        objs = json.loads(line.split("MPFB_REOPEN=", 1)[1])
        names = set(o[0] for o in objs)
        if {"Human", "clothes"} <= names:
            rep.add("PASS", "blend_reopen_check", objs)
        else:
            rep.add("FAIL", "blend_reopen_check",
                    "缺 Human/clothes: %s" % objs)
    except Exception as e:
        rep.add("FAIL", "blend_reopen_check", repr(e))


def guard_xref_cache(root, rep):
    """basemesh_xref 会 shutil.rmtree(cache_dir)；先确保它不在工程目录内。"""
    from bl_ext.blender_org.mpfb.services import LocationService
    cache_dir = os.path.abspath(LocationService.get_user_cache("basemesh_xref"))
    project = os.path.abspath(root)
    inside = os.path.normcase(cache_dir).startswith(
        os.path.normcase(project) + os.sep)
    if inside:
        rep.add("FAIL", "xref_cache_guard",
                "缓存目录位于工程内，拒绝执行以免误删工程文件: %s" % cache_dir)
        return False
    rep.add("PASS", "xref_cache_guard", cache_dir)
    return True


def probe_or_build(root, rep, build=False, outfit="MPFB_Test_Skirt"):
    if bpy is None:
        rep.add("FAIL", "bpy", "--probe/--build 必须在 Blender 内运行")
        return
    rep.add("PASS", "blender_version", bpy.app.version_string)
    enabled = sorted(a.module for a in bpy.context.preferences.addons)
    if MPFB_KEY not in enabled:
        rep.add("FAIL", "mpfb_enabled", "已启用插件里没有 %s" % MPFB_KEY)
        return
    rep.add("PASS", "mpfb_enabled", MPFB_KEY)
    missing = [op for op in CORE_OPS if not op_registered(op)]
    if missing:
        rep.add("FAIL", "mpfb_ops_registered", "未注册: %s" % missing)
        return
    rep.add("PASS", "mpfb_ops_registered",
            "%d 个核心 operator 已注册" % len(CORE_OPS))

    try:
        clear_scene()
        bpy.ops.mpfb.create_human()
        human = bpy.context.active_object
        if human is None or human.type != 'MESH':
            rep.add("FAIL", "create_human", "没有生成 MESH: %r" % human)
            return
        groups = [g.name for g in human.vertex_groups]
        rep.add("PASS", "create_human",
                "%s verts=%d groups=%d" %
                (human.name, len(human.data.vertices), len(groups)))
        rep.add("INFO", "human_vertex_groups", groups[:18])
    except Exception as e:
        rep.add("FAIL", "create_human", repr(e))
        log(traceback.format_exc())
        return

    cfg = None
    chosen_group = None
    try:
        cfg = ensure_mc_properties(rep)
        scene = bpy.context.scene
        for candidate in ("helper-skirt", "helper-tights", "body"):
            try:
                cfg.set_value("available_groups", candidate,
                              entity_reference=scene)
                chosen_group = cfg.get_value("available_groups",
                                             entity_reference=scene)
                break
            except Exception:
                continue
        if chosen_group:
            rep.add("PASS", "mc_available_groups", chosen_group)
        else:
            rep.add("INFO", "mc_available_groups",
                    "三个候选顶点组都设不上，extract 走插件默认")
    except Exception as e:
        rep.add("FAIL", "mc_scene_properties", repr(e))

    try:
        before = set(o.name for o in bpy.data.objects)
        bpy.ops.mpfb.extract_makeclothes_clothes()
        new_meshes = [o for o in bpy.data.objects
                      if o.name not in before and o.type == 'MESH']
        if len(new_meshes) != 1:
            rep.add("FAIL", "extract_makeclothes_clothes",
                    "预期恰好 1 个新网格，实际 %d 个" % len(new_meshes))
            return
        cloth = new_meshes[0]
        rep.add("PASS", "extract_makeclothes_clothes",
                "%s verts=%d group=%s" %
                (cloth.name, len(cloth.data.vertices), chosen_group))
    except Exception as e:
        rep.add("FAIL", "extract_makeclothes_clothes", repr(e))
        log(traceback.format_exc())
        return

    try:
        if cfg is not None:
            cfg.set_value("object_type", "Clothes",
                          entity_reference=bpy.context.scene)
        select_pair(human, cloth)
        r = bpy.ops.mpfb.mark_makeclothes_clothes()
        rep.add("PASS" if 'FINISHED' in r else "FAIL",
                "mark_makeclothes_clothes", str(r))
    except Exception as e:
        rep.add("FAIL", "mark_makeclothes_clothes", repr(e))

    try:
        ensure_uuid(cloth, rep)
        select_pair(human, cloth)
        r = bpy.ops.mpfb.check_makeclothes_clothes()
        rep.add("PASS" if 'FINISHED' in r else "FAIL",
                "check_makeclothes_clothes", str(r))
    except Exception as e:
        rep.add("FAIL", "check_makeclothes_clothes", repr(e))

    if not build:
        probe_legacy_addon(rep)
        rep.add("INFO", "build", "未启用 --build，本轮不落 .mhclo / .blend")
        return
    # build 模式跳过独立插件注册：它往 bpy.types.Scene 加 MH_* / mcTabs
    # 属性且 unregister 不清理，会污染随后保存的 .blend。
    rep.add("INFO", "legacy_register", "build 模式跳过，避免污染产物")

    trial = os.path.join(root, "Scripts", "MV", "_debug", "mpfb_trial")
    try:
        os.makedirs(trial, exist_ok=True)
        stamp = stamp_now()
        prefix = "%s_%s" % (outfit, stamp)
        mhclo = os.path.join(trial, prefix + ".mhclo")
        if not guard_xref_cache(root, rep):
            return
        select_pair(human, cloth)
        r = bpy.ops.mpfb.basemesh_xref()
        rep.add("PASS" if 'FINISHED' in r else "FAIL", "basemesh_xref", str(r))
        select_pair(human, cloth)
        r = bpy.ops.mpfb.write_makeclothes_clothes(filepath=mhclo)
        if os.path.isfile(mhclo):
            rep.add("PASS", "write_makeclothes_clothes",
                    "%s (%d B)" % (mhclo, os.path.getsize(mhclo)))
        else:
            rep.add("FAIL", "write_makeclothes_clothes",
                    "operator 返回 %s 但没有产出 %s" % (r, mhclo))
        blend = os.path.join(trial, prefix + ".blend")
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=blend, check_existing=False)
        if os.path.isfile(blend):
            rep.add("PASS", "save_blend", "%s (%d B)" %
                    (blend, os.path.getsize(blend)))
        ARTIFACTS.clear()
        ARTIFACTS.extend(artifact_record(os.path.join(trial, f))
                         for f in sorted(os.listdir(trial))
                         if f.startswith(prefix))
        rep.add("INFO", "artifacts",
                "%d 个产物已记入报告（含 sha256）" % len(ARTIFACTS))
        reopen_check(blend, rep)
    except Exception as e:
        rep.add("FAIL", "build", repr(e))
        log(traceback.format_exc())


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--doctor", action="store_true")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--outfit", default="MPFB_Test_Skirt")
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args(argv)
    if not (args.doctor or args.probe or args.build):
        args.doctor = True
    try:
        root = project_root()
    except Exception as e:
        log("FATAL 找不到工程根: %r" % e)
        return 1
    rep = Report()
    mode = "build" if args.build else ("probe" if args.probe else "doctor")
    rep.add("INFO", "mode", "%s (bpy=%s)" % (mode, bpy is not None))
    try:
        if args.doctor or args.build:
            static_doctor(root, rep)
        if args.probe or args.build:
            probe_or_build(root, rep, build=args.build, outfit=args.outfit)
    except Exception as e:
        rep.add("FAIL", "fatal", repr(e))
        log(traceback.format_exc())
    out = report_path(root, mode)
    summary = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
               "mode": mode, "root": root,
               "blender": bpy.app.version_string if bpy is not None else None,
               "verdict": rep.verdict, "counts": rep.counts,
               "checks": rep.items, "artifacts": ARTIFACTS}
    if args.no_report:
        rep.add("INFO", "report_write", "--no-report")
    else:
        tmp = out + ".tmp"
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
            os.replace(tmp, out)
            rep.add("PASS", "report_write", out)
        except (OSError, TypeError, ValueError) as e:
            rep.add("FAIL", "report_write", repr(e))
        # 用最终 checks 覆盖写一次，避免落盘报告比 stdout 少一条。
        summary.update({"verdict": rep.verdict, "counts": rep.counts,
                        "checks": list(rep.items)})
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
            os.replace(tmp, out)
        except (OSError, TypeError, ValueError):
            pass
    log("VERDICT=%s %s" % (rep.verdict, rep.counts))
    return 1 if (rep.counts["FAIL"] or
                 (mode == "build" and rep.counts["WARN"])) else 0


if __name__ == "__main__":
    sys.exit(main())
